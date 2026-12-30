"""Reprocessamento sem abrir os pesos ou executar inferência."""

import json
from pathlib import Path
from typing import Any
from rotalm.core.identity import fingerprint
from rotalm.bench.runner import results
from rotalm.bench.protocol import Study
from rotalm.bench.statistics import analyze, Pair
from rotalm.bench.verdict import Checks, verdict


def audit(root: Path) -> dict[str, Any]:
    envelope = json.loads((root / "plan.json").read_bytes())
    study = Study.model_validate(envelope["plan"]["study"])
    if study.digest != envelope["sha256"]:
        raise ValueError("Manifesto divergente")
    rows = results(root, study)
    planned = study.pairs()
    valid = {}
    errors = []
    for row in rows:
        i = row["pair"]["id"]
        if (
            not 0 <= i < len(planned)
            or row["pair"] != planned[i]
            or row["arm"] not in ("A", "B")
        ):
            raise ValueError("Pareamento divergente")
        key = (i, row["arm"])
        if row["status"] != "pass":
            errors.append(row["id"])
            continue
        if key in valid:
            raise ValueError("Observação duplicada")
        valid[key] = row["observation"]
    metrics = study.payload()
    strata = {}
    for cache in study.cache:
        samples = []
        cases = []
        for spec in planned:
            if spec["cache"] != cache:
                continue
            i = spec["id"]
            a, b = valid.get((i, "A")), valid.get((i, "B"))
            x = a["timing"][metrics["primary"]] if a else None
            y = b["timing"][metrics["primary"]] if b else None
            samples.append(Pair(spec["family"], spec["case"], spec["rep"], x, y))
            cases.append(
                dict(
                    id=i,
                    case=spec["case"],
                    gain_pct=100 * (x - y) / x if x and y is not None else None,
                    failed=not a or not b,
                )
            )
        analysis = analyze(
            samples,
            seed=study.settings.seed,
            resamples=metrics["bootstrap"],
            comparisons=len(study.cache),
        )
        checks = Checks(
            "H2" if study.settings.experimental else "H1",
            study.settings.source == "live_model",
            True,
            True,
            failures=tuple(errors),
            gain_margin=study.gain_pct,
            loss_margin=study.quality_margin,
            pending=("paridade ou qualidade externa",),
        )
        strata[cache] = verdict(checks, analysis, cases)
    stable = [
        (key, v["deterministic"], v.get("hits"), v.get("transfers"))
        for key, v in sorted(valid.items())
    ]
    return dict(
        plan=study.digest,
        deterministic=fingerprint(stable),
        valid=len(valid),
        failures=errors,
        results=strata,
        total_ns={
            f"{i}-{arm}": o["timing"]["total_ns"]
            for (i, arm), o in sorted(valid.items())
        },
    )
