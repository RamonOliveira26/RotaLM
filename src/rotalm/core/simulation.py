from dataclasses import asdict
import json
from typing import Any, cast
from rotalm.policy.eviction import Eviction
from rotalm.config.schema import Settings
from rotalm.core.errors import DomainError
from rotalm.core.identity import canonical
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
            db.publish(
                run,
                canonical(
                    {
                        "prompt": sample.prompt,
                        "expected": asdict(reference[sample.prompt]),
                        "actual": asdict(result),
                    }
                ),
            )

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
