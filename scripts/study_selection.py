"""H2 técnica. Usar a trajetória livre apenas para diagnóstico de divergência."""

import argparse
from itertools import product
import json
from pathlib import Path
from statistics import mean
from rotalm.bench.freeze import read_plan
from rotalm.bench.microstudy import trial
from rotalm.bench.series import PLAN, Row, launch, load
from rotalm.core.identity import fingerprint


def audit(data: Row, p: Row) -> list[Row]:
    samples = {}
    expected = set(product(p["cases"], p["selection"], range(p["reps"]), (False, True)))
    for r in data["rows"]:
        key = r["case"], r["arm"], r["rep"], r["forced"]
        if (
            key in samples
            or key not in expected
            or r["failed"]
            or r["tokens"] != p["length"]
            or r["tpot_ns"] is None
        ):
            raise ValueError("Amostra incompleta")
        samples[key] = r
    if set(samples) != expected:
        raise ValueError("Par ausente")
    summary = []
    for case, arm in product(p["cases"], p["selection"]):
        controlled = [samples[case, arm, i, True] for i in range(p["reps"])]
        free = [samples[case, arm, i, False] for i in range(p["reps"])]
        same = sum(
            r["output"] == samples[case, "lru", r["rep"], False]["output"] for r in free
        )
        omit = sum(
            samples[case, "lru", r["rep"], True]["pairs"] - r["pairs"]
            for r in controlled
        )
        if arm == "tau1" and (
            omit
            or same != len(free)
            or any(
                r["output"] != samples[case, "lru", r["rep"], True]["output"]
                for r in controlled
            )
        ):
            raise ValueError("Identidade violada")
        if arm == "mass" and omit <= 0:
            raise ValueError("Omissão ausente")
        summary.append(
            dict(
                case=case,
                arm=arm,
                omitted=omit,
                identical=same,
                quality_pp=None,
                margin=p["quality_margin_pp"],
                status="pending",
                **{
                    k: mean(r[k] for r in controlled)
                    for k in ("pairs", "tpot_ns", "read_bytes", "rss")
                },
            )
        )
    for a in summary:
        a["dominated_cost"] = any(
            b["case"] == a["case"]
            and all(b[k] <= a[k] for k in ("tpot_ns", "pairs"))
            and any(b[k] < a[k] for k in ("tpot_ns", "pairs"))
            for b in summary
        )
    return summary


def study(p: Row) -> Row:
    rows = []
    for case, forced, i in product(p["cases"], [True, False], range(p["reps"])):
        for arm in p["selection"] if i % 2 == 0 else reversed(p["selection"]):
            mode = "mass" if arm == "tau1" else arm
            r = trial(
                case,
                mode,
                forced=forced,
                tau=1 if arm == "tau1" else p["tau"],
                length=p["length"],
            )
            rows.append(dict(rep=i, arm=arm, **r))
    data = dict(plan=fingerprint(p), engine=p["engine"], series="H2", rows=rows)
    return {**data, "summary": audit(data, p)}


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--worker", action="store_true")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    p = read_plan(PLAN)
    if args.worker:
        print(json.dumps(study(p)))
    elif args.output:
        launch(Path(__file__), args.output, p)
        print(json.dumps(audit(load(args.output), p)))
    else:
        parser.error("Informe --output")


if __name__ == "__main__":
    main()
