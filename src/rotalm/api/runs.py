"""Submissão idempotente, planos e ciclo de vida."""

from rotalm.core.progress import Progress, progress
from typing import Any, Literal
from fastapi import FastAPI, Response, Query
from pydantic import BaseModel, ConfigDict, Field
import json
from rotalm.core.errors import DomainError
from rotalm.core.identity import fingerprint
from rotalm.core.resources import Resources
from rotalm.worker.queue import Queue
from rotalm.config.schema import Settings
from rotalm.model.tokenize import EXAMPLES
from rotalm.bench.protocol import Study
from rotalm.core.services import Services


class Key(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    key: str = Field(pattern=r"^[a-zA-Z0-9_-]{1,80}$")


class Submission(Key):
    resource: Literal["manual", "sage-e1", "mini", "granite-cpu"] = "manual"
    policy: str = Field(default="lru", max_length=80)
    capacity: int | None = Field(default=None, ge=1, le=256)
    text: str | None = Field(default=None, max_length=65536)
    example: str | None = Field(default=None, max_length=30)
    max_new_tokens: int = Field(default=16, ge=1, le=256)
    trace: bool = True


class LabRequest(Submission):
    resource: Literal["mini", "granite-cpu"] = "mini"
    policy: Literal["native", "lru", "contextual"] = "native"
    tau: float = Field(default=1, gt=0, le=1)
    consent: bool = False


class TextRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    text: str = Field(min_length=1, max_length=65536)
    output: int = Field(ge=1, le=256)


class Confirmation(Key):
    study: Study
    sha256: str = Field(pattern=r"^[a-f0-9]{64}$")


class Created(BaseModel):
    run_id: str
    location: str


class Status(BaseModel):
    run_id: str
    status: str
    created: str
    op: str | None
    previous: str | None
    result: str | None


class RunPage(BaseModel):
    items: list[Status]
    next: int | None


SELECT = """SELECT runs.rowid AS cursor,runs.id AS run_id,state AS status,created,op,previous,result
FROM runs JOIN attempts ON attempts.run_id=runs.id LEFT JOIN jobs ON jobs.run=runs.id """


def validated(study: Study) -> None:
    s = study.settings
    if (
        not set(study.cases) <= {"email-pt", "python-pt"}
        or study.index_id != "prefix-v1"
        or study.profile_id != "public-v1"
        or study.families != tuple(i.split("-")[0] for i in study.cases)
        or study.training != ("letter", "arithmetic")
        or study.validation
        or study.reserved
        or study.stage != "pilot"
        or study.runs > 2000
        or study.threads > 16
        or study.timeout_s > 1800
        or study.duration_limit_s > 86400
        or s.execution == "conditional"
        or s.max_new_tokens > 256
        or s.sampling != "greedy"
        or (
            s.mode != "simulation"
            and (s.layers, s.experts, s.top_k)
            != ((2, 4, 2) if s.source == "synthetic" else (24, 32, 8))
        )
    ):
        raise DomainError("CONFIG")


def mount(app: FastAPI, prefix: str) -> None:
    queue: Queue = app.state.queue
    catalog: Resources = app.state.resources
    services: Services = app.state.services
    path = prefix + "/runs"

    def created(response: Response, run: str) -> Created:
        location = path + "/" + run
        response.headers["Location"] = location
        return Created(run_id=run, location=location)

    @app.get(prefix + "/examples")
    def examples() -> dict[str, str]:
        return EXAMPLES

    @app.post(prefix + "/token-count")
    def count_tokens(request: TextRequest) -> dict[str, int]:
        from rotalm.model.tokenize import encode, local_tokenizer

        data = encode(
            local_tokenizer(), request.text, context=512, output=request.output
        )
        return {
            "count": len(data.tokens),
            "remaining": 512 - request.output - len(data.tokens),
        }

    @app.post(prefix + "/lab", status_code=202)
    def lab(body: LabRequest, response: Response) -> Created:
        return submit(body, response)

    @app.post(path, status_code=202)
    def submit(body: Submission, response: Response) -> Created:
        rid = body.resource
        policy = catalog.require("policies", body.policy)
        if rid not in policy.compatible:
            raise DomainError("CONFIG")
        if rid in ("manual", "sage-e1"):
            dataset = catalog.require("datasets", rid)
            if dataset.state == "missing":
                raise DomainError("RESOURCE")
            if body.text is not None or body.example is not None:
                raise DomainError("CONFIG")
            custom = policy.config
            if custom and body.capacity and body.capacity != custom.capacity:
                raise DomainError("CONFIG")
            b = (
                custom.capacity
                if custom
                else body.capacity or (2 if rid == "manual" else 32)
            )
            if rid == "manual" and b > 4:
                raise DomainError("CONFIG")
            cfg = Settings.model_validate(
                dict(
                    policy=custom.policy if custom else body.policy,
                    capacity=b,
                    **(
                        {}
                        if rid == "manual"
                        else dict(
                            source="public_trace", layers=40, experts=256, top_k=8
                        )
                    ),
                )
            )
            return created(
                response,
                queue.submit(
                    "demo" if rid == "manual" else "replay",
                    cfg.model_dump(),
                    body.key,
                    config=policy.id if custom else None,
                ),
            )
        tau = body.tau if isinstance(body, LabRequest) else 1.0
        if policy.id == "native":
            if body.capacity or tau != 1:
                raise DomainError("CONFIG")
        elif (
            not isinstance(body, LabRequest)
            or not body.capacity
            or body.capacity > (4 if rid == "mini" else 32)
            or (tau < 1 and (rid != "mini" or not body.consent))
        ):
            raise DomainError("CONFIG")
        if rid == "mini":
            if (
                body.text is not None
                or body.example is not None
                or body.max_new_tokens > 60
            ):
                raise DomainError("CONFIG")
        elif (
            (body.example is None) == (body.text is None)
            or (body.example is not None and body.example not in EXAMPLES)
            or (body.text is not None and not body.text.strip())
        ):
            raise DomainError("CONFIG")
        if catalog.require("models", rid).state == "missing":
            raise DomainError("MODEL")
        caps = services.resources()["capabilities"]
        if (
            not caps["observed"]["torch"]
            or not caps["observed"]["inference"]
            or (rid != "mini" and not caps["cpu_candidate"])
        ):
            raise DomainError("RESOURCE")
        args = dict(
            profile=rid,
            max_new_tokens=body.max_new_tokens,
            example=body.example,
            trace=body.trace,
            policy=policy.id,
            capacity=body.capacity,
            tau=tau,
        )
        with queue.lock:
            run = queue.submit(
                "trace" if body.trace else "generate",
                args,
                body.key,
                digest=fingerprint(body.text),
            )
            if body.text and queue.state(run) == "queued":
                queue.private[run] = body.text
        return created(response, run)

    @app.get(path)
    def runs(
        state: str | None = None,
        operation: str | None = None,
        before: int | None = Query(None, gt=0, lt=2**63),
        limit: int = Query(25, ge=1, le=100),
    ) -> RunPage:
        with queue.db.connect() as c:
            rows = c.execute(
                SELECT
                + "WHERE (? IS NULL OR state=?) AND (? IS NULL OR op=?) AND (? IS NULL OR runs.rowid<?) ORDER BY runs.rowid DESC LIMIT ?",
                (state, state, operation, operation, before, before, limit + 1),
            ).fetchall()
            return RunPage(
                items=[Status(**dict(r)) for r in rows[:limit]],
                next=rows[limit - 1]["cursor"] if len(rows) > limit else None,
            )

    @app.get(path + "/{run}")
    def detail(run: str) -> Status:
        with queue.db.connect() as c:
            row = c.execute(SELECT + "WHERE runs.id=?", (run,)).fetchone()
            if row is None:
                raise DomainError("RESOURCE")
            return Status(**dict(row))

    @app.post(path + "/{run}/cancel")
    def cancel(run: str) -> Status:
        queue.cancel(run)
        return detail(run)

    @app.post(path + "/{run}/retry", status_code=202)
    def retry(run: str, request: Key, response: Response) -> Created:
        with queue.db.connect() as c:
            row = c.execute(
                "SELECT op,body,config FROM jobs LEFT JOIN config_usage USING(run) WHERE run=?",
                (run,),
            ).fetchone()
            if not row:
                raise DomainError("RESOURCE")
            op, raw, config = row
        args = json.loads(raw)
        if args.get("tau", 1) < 1:
            raise DomainError("CONFIG")
        if (
            op in ("trace", "generate")
            and args["profile"] != "mini"
            and not args["example"]
        ):
            raise DomainError("CONFIG")
        if op == "campaign":
            if detail(run).status == "succeeded":
                raise DomainError("CONFIG")
            args.setdefault("resume", run)
        return created(
            response, queue.submit(op, args, request.key, previous=run, config=config)
        )

    @app.get(prefix + "/campaigns/{run}/progress")
    def campaign_progress(run: str) -> Progress:
        return progress(queue.db, run)

    @app.post(prefix + "/campaigns/plan")
    def plan(study: Study) -> dict[str, Any]:
        validated(study)
        return services.plan(study)

    @app.post(prefix + "/campaigns", status_code=202)
    def launch(request: Confirmation, response: Response) -> Created:
        study = request.study
        validated(study)
        if study.digest != request.sha256:
            raise DomainError("INTEGRITY")
        if study.blockers():
            raise DomainError("RESOURCE")
        return created(
            response,
            queue.submit(
                "campaign", {"study": study.model_dump(mode="json")}, request.key
            ),
        )
