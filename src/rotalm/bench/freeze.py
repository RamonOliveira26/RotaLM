"""O plano técnico só admite os dois casos públicos de desenvolvimento."""

import json
from pathlib import Path
from typing import Any
from rotalm.bench.microstudy import DEV, REV
from rotalm.bench.profiles import CAL
from rotalm.core.identity import fingerprint


def validate(plan: dict[str, Any]) -> int:
    if (
        tuple(plan["cases"]) != DEV
        or plan["reserved"]
        or plan["confirmatory"]
        or plan["engine"] != REV
        or plan["calibration"] != fingerprint(CAL)
        or plan["reps"] < 1
    ):
        raise ValueError("Partição ou versão incompatível")
    runs = (
        len(DEV)
        * plan["reps"]
        * (len(plan["exact"]) * len(plan["cache"]) + 2 * len(plan["selection"]))
    )
    if (
        runs > plan["runs_limit"]
        or runs * 65536 > plan["bytes"]
        or runs * 0.1 > plan["seconds"]
    ):
        raise ValueError("Cota excedida")
    return int(runs)


def read_plan(path: Path) -> dict[str, Any]:
    plan: dict[str, Any] = json.loads(path.read_bytes())
    validate(plan)
    if fingerprint(plan) != path.with_suffix(".sha256").read_text().strip():
        raise ValueError("Plano alterado")
    return plan
