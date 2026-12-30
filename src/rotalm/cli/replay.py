"""Replay offline e inspeção de resultados locais."""

from argparse import Namespace
from importlib.util import find_spec
from itertools import batched
import json
from pathlib import Path
import sys
from typing import Any

from rotalm.config.schema import Settings, resolve
from rotalm.core.errors import DomainError
from rotalm.core.identity import canonical
from rotalm.data.traces import Layout, ordered, raw
from rotalm.model.registry import state_root
from rotalm.storage.catalog import Catalog


from rotalm.core.simulation import demo, pilot, read_result


def execute(db: Catalog, args: Namespace) -> dict[str, Any]:
    if args.command == "inspect":
        return read_result(db, args.id)
    run = db.create()
    db.transition(run, "preparing")
    try:
        report: dict[str, Any] = {
            "run_id": run,
            "schema_version": 1,
            "mode": "simulation",
            "unit": "demandas lógicas",
            "status": "succeeded",
        }
        db.transition(run, "running")
        if args.command == "import-trace":
            rows = ordered(
                raw(Path(args.path)),
                Layout(args.layers, args.experts, weighted=not args.unweighted),
            )
            files = []
            count = demands = 0
            for group in batched(rows, 256):
                allowed = {
                    "schema_version",
                    "source",
                    "run_id",
                    "request_id",
                    "layer",
                    "step",
                    "token_pos",
                    "phase",
                    "experts",
                    "weights",
                    "executed",
                    "resident_before",
                    "hits",
                    "demand_loads",
                    "prefetch_completed",
                    "evicted",
                    "duration_ns",
                    "bytes_transferred",
                    "estimated_bytes",
                    "output_index",
                    "logits",
                }
                files.append(
                    db.publish(
                        run,
                        b"".join(
                            canonical({k: v for k, v in row.items() if k in allowed})
                            + b"\n"
                            for row in group
                        ),
                    )
                )
                count += len(group)
                demands += sum(len(row["experts"]) for row in group)
            report.update(source="import", routes=count, demands=demands, files=files)
        else:
            cfg = (
                Settings(expert_bytes=64)
                if args.command == "demo"
                else resolve(Path(args.config))
            )
            if cfg.mode != "simulation" or cfg.source not in (
                "synthetic",
                "public_trace",
            ):
                raise DomainError("CONFIG")
            report.update(
                source=cfg.source,
                capacity=cfg.capacity,
                policy=cfg.policy,
                config=cfg.model_dump(),
            )
            if cfg.source == "synthetic":
                report.update(demo(cfg))
                if args.command == "demo" and find_spec("torch") is not None:
                    from rotalm.model.miniature import micro, weights

                    _, routes = micro(weights())
                    report["micro_routes"] = routes
            else:
                report.update(pilot(db, run, cfg, args.check))
        db.transition(run, "finalizing")
        db.publish(run, canonical(report))
        db.transition(run, "succeeded")
        return report
    except KeyboardInterrupt:
        db.transition(run, "cancel_requested", "user")
        db.transition(run, "cancelled")
        raise DomainError("CANCEL") from None
    except Exception:
        db.transition(run, "failed", "internal")
        print(f"Consulte rotalm inspect {run}", file=sys.stderr)
        raise


def replay(args: Namespace) -> int:
    try:
        result = execute(Catalog(state_root().parent), args)
    except (OSError, ValueError, DomainError) as exc:
        error = (
            exc
            if isinstance(exc, DomainError)
            else DomainError("RESOURCE" if isinstance(exc, OSError) else "CONFIG")
        )
        print(json.dumps(error.public()), file=sys.stderr)
        return error.status
    if args.json:
        print(json.dumps(result))
    else:
        print(
            f"Execução {result['run_id']} | {result['status']} | {result.get('source', '')}"
        )
        if "steps" in result:
            print("Simulação | passo | pedidos | prontos | acertos | expulsos | depois")
            for i, step in enumerate(result["steps"]):
                print(
                    i,
                    step["requested"],
                    step["prefix"]["ready"],
                    step["hits"],
                    step["evicted"],
                    step["after"],
                    sep=" | ",
                )
            print(
                f"B={result['capacity']} | {result['hits']} de {result['demands']} acertos | {result['loads']} cargas lógicas"
            )
            if "micro_routes" in result:
                print("Micro-MoE sintético executado em CPU.")
        elif "by_task" in result:
            print("Simulação | tarefa | demandas | acertos LRU | cargas com pré-carga")
            for task, stats in result["by_task"].items():
                print(
                    task,
                    stats["demands"],
                    stats["cold_hits"],
                    stats["warm_loads"],
                    sep=" | ",
                )
            print(result["counts"])
        else:
            print(json.dumps(result, ensure_ascii=False))
    return 0
