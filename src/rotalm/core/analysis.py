"""Consultas de pesquisa somente em resultados fechados."""

from collections.abc import Iterator, Iterable
import json
from typing import Any, Literal
from pydantic import BaseModel
from rotalm.storage.catalog import Catalog
from rotalm.core.identity import canonical, fingerprint
from rotalm.core.errors import DomainError

Row = dict[str, Any]
FIELDS = (
    "source",
    "mode",
    "profile",
    "revision",
    "precision",
    "device",
    "policy",
    "capacity",
    "example",
    "max_new_tokens",
    "phase",
    "execution",
    "tau",
    "hardware",
    "campaign",
    "sha256",
    "stop",
)
METRICS = (
    "hits",
    "demands",
    "loads",
    "input_count",
    "output_count",
    "ttft_ns",
    "tpot_ns",
    "latency_ns",
    "read_bytes",
    "peak_bytes",
    "energy_j",
    "valid",
    "attempts",
    "failures",
    "quality",
    "executed_pairs",
    "engine_ttft_ns",
    "decision_ns",
    "copy_ns",
    "overlap_ns",
    "wait_ns",
)
ROUTE_FIELDS = (
    "phase",
    "step",
    "token_pos",
    "layer",
    "experts",
    "weights",
    "executed",
    "hits",
    "demand_loads",
    "evicted",
    "resident_before",
    "prefetch_completed",
    "waiting",
    "bytes_transferred",
    "duration_ns",
    "transfers",
    "prediction",
    "shared",
    "effective_weights",
    "omitted",
)


class Summary(BaseModel):
    run_id: str
    status: Literal["succeeded"] = "succeeded"
    schema_version: Literal[1] = 1
    parameters: Row
    metrics: dict[str, float | int | None]
    missing: dict[str, str]
    routes: int


class Page(BaseModel):
    items: list[Row]
    total: int
    next: int | None
    demands: int
    hits: int | None


class Comparison(BaseModel):
    left: Summary
    right: Summary
    incompatible: list[str]
    causal: bool
    differences: dict[str, dict[str, float | None]]


def manifest(db: Catalog, run: str) -> Row:
    with db.connect() as c:
        if db._state(c, run) != "succeeded":
            raise DomainError("CONFIG")
        row = c.execute(
            "SELECT id FROM artifacts WHERE run_id=? ORDER BY rowid DESC LIMIT 1",
            (run,),
        ).fetchone()
    if not row:
        raise DomainError("RESOURCE")
    data = json.loads(db.read(run, row[0]))
    if (
        not isinstance(data, dict)
        or data.get("run_id") != run
        or data.get("status") != "succeeded"
    ):
        raise DomainError("INTEGRITY")
    return data


def summarize(db: Catalog, run: str) -> Summary:
    row = manifest(db, run)
    params = {k: row.get(k) for k in FIELDS}
    if row.get("steps"):
        params.update(profile="manual", revision="manual-v1", phase="decode")
    if row.get("source") == "public_trace":
        params.update(profile="sage-e1", phase="decode")
        counts = row["counts"]
        row.update(
            hits=counts["cold_hits"],
            demands=counts["demands"],
            loads=counts["demands"] - counts["cold_hits"],
            routes=counts["demands"] // 8,
        )
    if row.get("source") == "import":
        params["source"] = "local_trace"
    metrics = {k: row.get(k) for k in METRICS}
    reason = (
        "simulação sem telemetria física"
        if params["mode"] == "simulation"
        else "sem captura"
    )
    return Summary(
        run_id=run,
        parameters=params,
        metrics=metrics,
        missing={k: reason for k, v in metrics.items() if v is None},
        routes=row.get("routes", len(row.get("steps", []))),
    )


def routes(db: Catalog, run: str) -> Iterator[Row]:
    info = manifest(db, run)
    for i, step in enumerate(info.get("steps", [])):
        yield dict(
            phase="decode",
            step=i,
            token_pos=i,
            layer=0,
            experts=step["requested"],
            hits=step["hits"],
            demand_loads=step["misses"],
            evicted=step["evicted"],
            resident_before=step["prefix"]["ready"],
            waiting=step["waiting"],
            prediction=step["prediction"],
            transfers=step["loads"],
        )
    if info.get("source") == "public_trace":
        from rotalm.data import e1

        try:
            for sample in e1.load(db.root / "datasets" / e1.REV / e1.NAME):
                yield from sample.rows()
        except (ValueError, OSError):
            raise DomainError("INTEGRITY") from None
        return
    for key in info.get("route_artifacts") or info.get("files") or []:
        for line in db.read(run, key).splitlines():
            yield json.loads(line)


def page(
    rows: Iterable[Row],
    *,
    layer: int | None = None,
    start: int = 0,
    stop: int = 2**63,
    phase: str | None = None,
    offset: int = 0,
    limit: int = 100,
) -> Page:
    if start >= stop or start < 0 or offset < 0 or not 1 <= limit <= 256:
        raise DomainError("CONFIG")
    total = hits = demands = 0
    measured = True
    items = []
    size = 0
    for row in rows:
        if (
            (layer is not None and layer != row["layer"])
            or (phase and phase != row["phase"])
            or not start <= row["token_pos"] < stop
        ):
            continue
        if offset <= total < offset + limit:
            item = {k: row[k] for k in ROUTE_FIELDS if k in row}
            size += len(canonical(item))
            if size > 900000:
                raise DomainError("RESOURCE")
            items.append(item)
        total += 1
        demands += len(row["experts"])
        if row.get("hits") is None:
            measured = False
        else:
            hits += len(row["hits"])
    return Page(
        items=items,
        total=total,
        next=offset + limit if offset + limit < total else None,
        demands=demands,
        hits=hits if measured and total else None,
    )


def compare(a: Summary, b: Summary, exploratory: bool = False) -> Comparison:
    keys = (
        "profile",
        "revision",
        "precision",
        "device",
        "hardware",
        "source",
        "mode",
        "phase",
        "capacity",
        "example",
        "max_new_tokens",
    )
    issues = [k for k in keys if a.parameters[k] != b.parameters[k]]
    x, y = a.parameters["policy"], b.parameters["policy"]
    if not x or not y or (x != y and "native" in (x, y)):
        issues.append("policy")
    if a.parameters["mode"] != "simulation" and any(
        a.parameters[k] is None
        for k in (
            ("hardware", "phase")
            if a.parameters["profile"] == "mini"
            else ("hardware", "phase", "example")
        )
    ):
        issues.append("protocol")
    if a.run_id == b.run_id:
        issues.append("same_id")
    if issues and not exploratory:
        raise DomainError("CONFIG")
    diff: dict[str, dict[str, float | None]] = {}
    if not issues:
        for k, base in a.metrics.items():
            right = b.metrics[k]
            if base is not None and right is not None:
                diff[k] = dict(
                    delta=right - base,
                    percent=100 * (right - base) / base if base else None,
                )
    return Comparison(
        left=a, right=b, incompatible=issues, causal=False, differences=diff
    )


def export(db: Catalog, run: str, parameters: bool) -> str:
    summary = summarize(db, run)
    body = summary.model_dump(exclude=set() if parameters else {"parameters"})
    key = fingerprint(body)
    with db.connect(True) as c:
        c.execute(
            "CREATE TABLE IF NOT EXISTS exports(id TEXT PRIMARY KEY,run TEXT REFERENCES runs,params INTEGER)"
        )
        c.execute("INSERT OR IGNORE INTO exports VALUES(?,?,?)", (key, run, parameters))
    return key


def download(db: Catalog, key: str) -> bytes:
    with db.connect() as c:
        if not c.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='exports'"
        ).fetchone():
            raise DomainError("RESOURCE")
        row = c.execute("SELECT run,params FROM exports WHERE id=?", (key,)).fetchone()
    if not row:
        raise DomainError("RESOURCE")
    payload = summarize(db, row[0]).model_dump(
        exclude=set() if row[1] else {"parameters"}
    )
    if fingerprint(payload) != key:
        raise DomainError("INTEGRITY")
    return canonical(payload)
