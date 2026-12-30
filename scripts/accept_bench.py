"""Ensaio offline de reprodutibilidade. Saída sempre em pasta nova."""

import argparse
from pathlib import Path
import json
from statistics import median
from typing import Any
from rotalm.bench.audit import audit
from rotalm.bench.protocol import Study
from rotalm.bench.runner import run, persist
from rotalm.config.schema import Settings


def accept(root: Path) -> dict[str, Any]:
    root.mkdir(parents=True, exist_ok=False)
    reports = {}
    for detailed in (False, True):
        key = "detailed" if detailed else "minimal"
        folder = root / key
        plan = Study(
            settings=Settings(policy="contextual", paired_with="lru"),
            cache=("cold",),
            detailed=detailed,
        )
        if run(plan, folder)["status"] != "complete":
            raise ValueError("Ensaio incompleto")
        reports[key] = audit(folder)
    a, b = reports["minimal"], reports["detailed"]
    if a["deterministic"] != b["deterministic"]:
        raise ValueError("Interferência no resultado")
    changes = [b["total_ns"][k] - v for k, v in a["total_ns"].items()]
    report = dict(
        primary="minimal",
        difference_ns=changes,
        median_ns=median(changes),
        reports=reports,
    )
    persist(root / "report.json", report)
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=Path)
    parser.add_argument("--audit", action="store_true")
    args = parser.parse_args()
    print(
        json.dumps(
            audit(args.folder) if args.audit else accept(args.folder),
            ensure_ascii=False,
        )
    )
