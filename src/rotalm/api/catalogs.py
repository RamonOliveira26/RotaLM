from typing import Any
from rotalm.data.traces import Layout, ordered, summary
from rotalm.core.identity import canonical
from fastapi import FastAPI, Query, Request
from pydantic import BaseModel, ConfigDict, Field
from rotalm.core.resources import Resources, Kind, Policy, Page, Resource, KINDS
from rotalm.core.errors import DomainError


class Preparation(BaseModel):
    model_config = ConfigDict(extra="forbid")
    resource: str = Field(max_length=80)
    key: str = Field(pattern=r"^[a-zA-Z0-9_-]{1,80}$")


class Upload(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    layers: int = Field(ge=1, le=256)
    experts: int = Field(ge=1, le=4096)
    rows: list[dict[str, Any]] = Field(min_length=1, max_length=1024)


def mount(app: FastAPI, prefix: str) -> None:
    catalog = Resources(app.state.db)
    app.state.resources = catalog

    def listing(kind: Kind) -> None:
        @app.get(prefix + "/" + kind, operation_id="list_" + kind)
        def page(
            after: str = Query("", max_length=80), limit: int = Query(50, ge=1, le=100)
        ) -> Page:
            return catalog.page(kind, after, limit)

    for kind in KINDS:
        listing(kind)

    @app.get(prefix + "/resources/{kind}/{id}")
    def resource(kind: Kind, id: str) -> Resource:
        return catalog.require(kind, id)

    @app.post(prefix + "/policies")
    async def register(request: Request, policy: Policy) -> Resource:
        if len(await request.body()) > 4096:
            raise DomainError("CONFIG")
        return catalog.add(policy)

    @app.delete(prefix + "/policies/{id}")
    def remove(id: str) -> dict[str, str]:
        catalog.remove(id)
        return {"removed": id}

    @app.post(prefix + "/prepare", status_code=202)
    def prepare(body: Preparation) -> dict[str, str]:
        kind: Kind = "datasets" if body.resource == "sage-e1" else "models"
        row = catalog.require(kind, body.resource)
        if row.state == "builtin":
            raise DomainError("CONFIG")
        return {
            "run_id": app.state.queue.submit("prepare", dict(resource=row.id), body.key)
        }

    @app.post(prefix + "/imports", status_code=201)
    def import_rows(body: Upload) -> dict[str, str]:
        fields = {"phase", "step", "token_pos", "layer", "experts", "weights"}
        try:
            rows = list(ordered(body.rows, Layout(body.layers, body.experts)))
            if len({(r["run_id"], r["request_id"]) for r in rows}) != 1:
                raise ValueError
            payload = b"".join(
                canonical({k: r[k] for k in fields}) + b"\n" for r in rows
            )
        except (ValueError, TypeError, KeyError, OverflowError):
            raise DomainError("CONFIG") from None
        db = catalog.db
        run = db.create()
        db.transition(run, "preparing")
        try:
            db.transition(run, "running")
            key = db.publish(run, payload)
            db.transition(run, "finalizing")
            db.publish(
                run,
                canonical(
                    dict(
                        schema_version=1,
                        run_id=run,
                        status="succeeded",
                        source="import",
                        mode="simulation",
                        files=[key],
                        **summary(rows),
                    )
                ),
            )
            db.transition(run, "succeeded")
        except Exception:
            db.transition(run, "failed", "internal")
            raise
        return {"run_id": run}
