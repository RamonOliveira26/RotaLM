"""Isolamento por série. Só aceita uma saída nova e preserva falhas."""

import json
from pathlib import Path
import subprocess
import sys
from typing import Any
from time import monotonic
from rotalm.core.identity import canonical, fingerprint
from rotalm.bench.freeze import read_plan

Row = dict[str, Any]
PLAN = Path("examples/studies/technical.json")


def launch(script: Path, target: Path, plan: Row) -> None:
    start = monotonic()
    with target.open("xb") as stream:
        try:
            proc = subprocess.run(
                [sys.executable, str(script), "--worker"],
                capture_output=True,
                timeout=plan["seconds"],
                check=False,
            )
            if proc.returncode:
                raise RuntimeError("worker " + str(proc.returncode))
            data = json.loads(proc.stdout)
            if (
                data["plan"] != fingerprint(plan)
                or len(proc.stdout) > plan["bytes"]
                or monotonic() - start > plan["seconds"]
            ):
                raise ValueError("Cota ou identidade inválida")
            stream.write(canonical(dict(sha256=fingerprint(data), data=data)) + b"\n")
        except (
            OSError,
            ValueError,
            RuntimeError,
            KeyError,
            subprocess.TimeoutExpired,
        ) as e:
            stream.write(
                canonical(
                    dict(
                        status="failed",
                        reason=type(e).__name__,
                        plan=fingerprint(plan),
                        exit_code=proc.returncode
                        if isinstance(e, RuntimeError)
                        else None,
                    )
                )
            )
            raise


def load(path: Path) -> Row:
    envelope = json.loads(path.read_bytes())
    if envelope.get("status") == "failed":
        raise ValueError("Série interrompida")
    data: Row = envelope["data"]
    if fingerprint(data) != envelope["sha256"] or data["plan"] != fingerprint(
        read_plan(PLAN)
    ):
        raise ValueError("Série divergente")
    return data
