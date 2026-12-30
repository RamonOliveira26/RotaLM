"""Replay offline e inspeção de resultados locais."""

from argparse import Namespace
from dataclasses import asdict
from importlib.util import find_spec
from itertools import batched
import json
from pathlib import Path
import sys
from typing import Any, cast
from rotalm.policy.eviction import Eviction

from rotalm.config.schema import Settings, resolve
from rotalm.core.errors import DomainError
from rotalm.core.identity import canonical
from rotalm.data.traces import Layout, ordered, raw
from rotalm.model.registry import state_root
from rotalm.replay.engine import Budget, Replay
from rotalm.storage.catalog import Catalog


def demo(config: Settings) -> dict[str, Any]:
    if (config.layers, config.experts, config.top_k) != (
        1,
        4,
        2,
    ) or config.policy not in ("lru", "lfu", "fifo", "random", "none"):
        raise DomainError("CONFIG")
    engine = Replay(
        Budget(config.capacity, config.budget_bytes),
        policy=cast(Eviction, config.policy),
        size=lambda layer, i: config.expert_bytes or 64,
        seed=config.seed,
    )
    events = [engine.step(0, group) for group in [(0, 1), (1, 2), (2, 1), (3, 0)]]
    return {
        "hits": sum(len(s.hits) for s in events),
        "demands": 8,
        "loads": sum(len(s.loads) for s in events),
        "steps": [asdict(s) for s in events],
    }


def pilot(db: Catalog, run: str, config: Settings, check: bool) -> dict[str, Any]:
    from rotalm.data.e1 import load, REV
    from rotalm.policy.profiles import Profiles
    from rotalm.replay.pilot import calculate, recount
    from rotalm.replay.warmup import windows

    b = config.capacity
    if (
        not b
        or config.policy != "lru"
        or (config.layers, config.experts, config.top_k) != (40, 256, 8)
    ):
        raise DomainError("CONFIG")
    samples = load()
    profiles = Profiles(samples)
    reference = recount(samples, b) if check else {}
    classes: dict[str, dict[str, int]] = {}
    totals: dict[str, int] = {}
    files = {}
    for sample in samples:
        result = calculate(sample, profiles, b)
        if check and result != reference[sample.prompt]:
            key = db.publish(
                run,
                canonical(
                    {
                        "prompt": sample.prompt,
                        "expected": asdict(reference[sample.prompt]),
                        "actual": asdict(result),
                    }
                ),
            )
            print(f"Divergência em {run}/{key}", file=sys.stderr)
            raise DomainError("INTEGRITY")
        profile = profiles.fixed(sample.prompt, b, "task_diagnostic")
        report = {
            "request_id": sample.prompt,
            "capacity": b,
            "task": sample.task,
            "counts": asdict(result),
            "windows": {
                str(p): [asdict(row) for row in windows(sample, b, profile, p)]
                for p in sorted({0, b, *(i for i in (4, 8, 16, 32) if i <= b)})
            },
        }
        files[str(sample.prompt)] = db.publish(run, canonical(report))
        for key, value in asdict(result).items():
            by_class = classes.setdefault(sample.task, {})
            by_class[key] = by_class.get(key, 0) + value
            totals[key] = totals.get(key, 0) + value
    return {
        "revision": REV,
        "by_task": classes,
        "files": files,
        "counts": totals,
        "verified": check,
    }


def read_result(db: Catalog, run: str) -> dict[str, Any]:
    with db.connect() as conn:
        status = db._state(conn, run)
    artifacts = db.manifest(run)
    if status == "succeeded":
        for item in artifacts:
            data = db.read(run, str(item["id"]))
            try:
                info = json.loads(data)
            except ValueError:
                continue
            if (
                isinstance(info, dict)
                and info.get("run_id") == run
                and info.get("status") == status
            ):
                return dict(info)
    return {"run_id": run, "status": status, "artifacts": artifacts}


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
