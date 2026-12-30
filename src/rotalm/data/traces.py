"""Contrato C5. Entrada incremental, ordenação externa e validação por manifesto."""

from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from importlib import import_module
from itertools import batched
import json
import math
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
from typing import Any

from rotalm.storage.catalog import Catalog

Row = dict[str, Any]


@dataclass(frozen=True)
class Layout:
    layers: int
    experts: int
    complete: bool = True
    weighted: bool = True
    positions: int | None = None
    first: int | None = None


def schema() -> Any:
    pa = import_module("pyarrow")
    fields = []
    for name in (
        "schema_version",
        "run_id",
        "request_id",
        "source",
        "phase",
        "step",
        "token_pos",
        "layer",
    ):
        kind = (
            pa.string()
            if name in ("run_id", "request_id", "source", "phase")
            else pa.int64()
        )
        fields.append(pa.field(name, kind, nullable=False))
    for name in (
        "experts",
        "weights",
        "executed",
        "resident_before",
        "hits",
        "demand_loads",
        "prefetch_completed",
        "evicted",
        "logits",
    ):
        kind = pa.float64() if name in ("weights", "logits") else pa.int64()
        fields.append(pa.field(name, pa.list_(kind), nullable=name != "experts"))
    for name in ("duration_ns", "bytes_transferred", "estimated_bytes", "output_index"):
        fields.append(pa.field(name, pa.int64()))
    for name in ("missing_reason", "normalization", "category"):
        fields.append(pa.field(name, pa.string()))
    return pa.schema(fields, metadata={b"rotalm": b"1"})


def validate(row: Row, layout: Layout) -> Row:
    def ensure(ok: bool, name: str) -> None:
        if not ok:
            raise ValueError(name)

    ensure(
        type(row.get("schema_version")) is int and row["schema_version"] == 1,
        "schema_version",
    )
    ensure(
        row.get("source") in ("synthetic", "public_trace", "local_trace", "live_model"),
        "source",
    )
    ensure(row.get("phase") in ("prefill", "decode"), "phase")
    for key in ("run_id", "request_id"):
        ensure(isinstance(row.get(key), str) and 0 < len(row[key]) <= 128, key)
    for key in ("step", "token_pos", "layer"):
        ensure(type(row.get(key)) is int and 0 <= row[key] < 2**63, key)
    ensure(row["layer"] < layout.layers, "layer")
    for key in (
        "experts",
        "executed",
        "resident_before",
        "hits",
        "demand_loads",
        "prefetch_completed",
        "evicted",
    ):
        ids = row.get(key)
        if key != "experts" and ids is None:
            continue
        ensure(
            isinstance(ids, list)
            and (key != "experts" or len(ids) > 0)
            and all(type(v) is int and 0 <= v < layout.experts for v in ids)
            and len(set(ids)) == len(ids),
            key,
        )
    for key in ("weights", "logits"):
        values = row.get(key)
        if values is None:
            ensure(key != "weights" or not layout.weighted, key)
        else:
            ensure(
                isinstance(values, list)
                and len(values)
                == (len(row["experts"]) if key == "weights" else layout.experts)
                and all(
                    type(v) in (int, float)
                    and math.isfinite(v)
                    and (key == "logits" or v >= 0)
                    for v in values
                ),
                key,
            )
    for key in ("duration_ns", "bytes_transferred", "estimated_bytes", "output_index"):
        value = row.get(key)
        ensure(value is None or type(value) is int and 0 <= value < 2**63, key)
    result = dict(row)
    if row.get("duration_ns") is None or row.get("bytes_transferred") is None:
        result["missing_reason"] = row.get("missing_reason") or "telemetria ausente"
    return {key: value for key, value in result.items() if value is not None}


def write(path: Path, rows: Iterable[Row], batch: int = 256) -> None:
    if path.suffix == ".jsonl":
        with path.open("w", encoding="utf-8") as out:
            for row in rows:
                out.write(json.dumps(row, allow_nan=False) + "\n")
        return
    pa = import_module("pyarrow")
    with pa.OSFile(str(path), "wb") as file, pa.ipc.new_file(file, schema()) as writer:
        for block in batched(rows, batch):
            writer.write_batch(pa.RecordBatch.from_pylist(list(block), schema=schema()))


def raw(path: Path, batch: int = 256) -> Iterator[Row]:
    if path.suffix == ".jsonl":
        with path.open("rb") as stream:
            line = 0
            while data := stream.readline(1024**2 + 1):
                line += 1
                try:
                    if len(data) > 1024**2 or not data.endswith(b"\n"):
                        raise ValueError()
                    yield json.loads(data)
                except ValueError as exc:
                    raise ValueError(
                        f"bloco {(line - 1) // batch + 1}, linha {line}, JSONL"
                    ) from exc
    else:
        pa = import_module("pyarrow")
        with pa.memory_map(str(path), "r") as source:
            reader = pa.ipc.open_file(source)
            if not reader.schema.equals(schema(), check_metadata=True):
                raise ValueError("schema_version")
            for i in range(reader.num_record_batches):
                group = reader.get_batch(i)
                for offset in range(0, len(group), batch):
                    yield from group.slice(offset, batch).to_pylist()


def local(db: Catalog, run: str, manifest: str) -> Iterator[Row]:
    info = json.loads(db.read(run, manifest))
    for artifact in info["route_artifacts"]:
        for line in db.read(run, artifact).splitlines():
            yield dict(
                json.loads(line),
                schema_version=1,
                source="local_trace",
                run_id=run,
                request_id=run,
                normalization="top-k softmax",
            )


def ordered(rows: Iterable[Row], layout: Layout, batch: int = 256) -> Iterator[Row]:
    if batch < 1 or layout.layers < 1 or layout.experts < 1:
        raise ValueError("layout")
    with TemporaryDirectory() as folder:
        db = sqlite3.connect(Path(folder) / "order.db")
        try:
            db.execute("PRAGMA cache_size=-2048")
            db.execute(
                "CREATE TABLE t(r,q,p,s,t,l,data,PRIMARY KEY(r,q,p,s,t,l)) WITHOUT ROWID"
            )
            for line, raw_row in enumerate(rows, 1):
                try:
                    if not isinstance(raw_row, dict):
                        raise ValueError("objeto")
                    row = validate(raw_row, layout)
                    db.execute(
                        "INSERT INTO t VALUES(?,?,?,?,?,?,?)",
                        (
                            row["run_id"],
                            row["request_id"],
                            int(row["phase"] == "decode"),
                            row["step"],
                            row["token_pos"],
                            row["layer"],
                            json.dumps(row, allow_nan=False),
                        ),
                    )
                except (sqlite3.IntegrityError, ValueError) as exc:
                    field = (
                        "chave" if isinstance(exc, sqlite3.IntegrityError) else str(exc)
                    )
                    raise ValueError(
                        f"bloco {(line - 1) // batch + 1}, linha {line}, campo {field}"
                    ) from exc
            last = None
            seen = 0
            for r, q, p, s, t, layer, data in db.execute(
                "SELECT * FROM t ORDER BY r,q,p,s,t,l"
            ):
                if layout.complete:
                    if last != (r, q):
                        if last is not None:
                            check_total(seen, layout)
                        last = (r, q)
                        seen = 0
                        first = t if layout.first is None else layout.first
                    if (
                        layer != seen % layout.layers
                        or t != first + seen // layout.layers
                    ):
                        raise ValueError(f"lacuna na posição {t}, camada {layer}")
                    seen += 1
                yield json.loads(data)
            if layout.complete:
                check_total(seen, layout)
        finally:
            db.close()


def check_total(seen: int, layout: Layout) -> None:
    if (
        not seen
        or seen % layout.layers
        or (layout.positions is not None and seen != layout.positions * layout.layers)
    ):
        raise ValueError("captura incompleta")


def summary(rows: Iterable[Row]) -> dict[str, int]:
    count = demands = 0
    for row in rows:
        count += 1
        demands += len(row["experts"])
    return {"routes": count, "demands": demands}
