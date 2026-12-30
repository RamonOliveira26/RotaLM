"""H1 e H3 técnicas. Repetições não são famílias independentes."""

import argparse
from pathlib import Path
from statistics import mean
from itertools import product
import json
from rotalm.bench.series import PLAN, Row, launch, load
from rotalm.bench.freeze import read_plan
from rotalm.bench.microstudy import trial
from rotalm.core.identity import fingerprint


def audit(data: Row, p: Row) -> list[Row]:
    rows = data["rows"]
    expected = set(product(p["cache"], p["cases"], range(p["reps"]), p["exact"]))
    seen = set()
    checks = {(r["case"], r["mode"]): r for r in data["checks"]}
    for case in p["cases"]:
        values = [checks[case, m] for m in ["native", *p["exact"]]]
        if len({(v["output"], v["routes"]) for v in values}) != 1 or not all(
            v["routes"] for v in values
        ):
            raise ValueError("Rotas ou IDs divergentes")
    for r in rows:
        key = (r["cache"], r["case"], r["rep"], r["mode"])
        if (
            key in seen
            or key not in expected
            or r["warm"] != (r["cache"] == "warm")
            or r["failed"]
            or r["diagnostic"]
            or r["tokens"] != p["length"]
            or r["output"] != checks[r["case"], "native"]["output"]
        ):
            raise ValueError("Par inválido")
        seen.add(key)
    if seen != expected or len({r["limit"] for r in rows}) != 1:
        raise ValueError("Orçamento ou pares divergentes")
    summary = []
    for cache, case, mode in product(p["cache"], p["cases"], p["exact"]):
        group = [
            r for r in rows if (r["cache"], r["case"], r["mode"]) == (cache, case, mode)
        ]
        summary.append(
            dict(
                cache=cache,
                case=case,
                mode=mode,
                **{
                    k: mean(r[k] for r in group)
                    for k in (
                        "ttft_ns",
                        "tpot_ns",
                        "decision_ns",
                        "search_ns",
                        "read_bytes",
                        "waste",
                        "rss",
                    )
                },
            )
        )
    return summary


def study(p: Row) -> Row:
    checks = [
        trial(case, m, trace=True, length=p["length"])
        for case in p["cases"]
        for m in ["native", *p["exact"]]
    ]
    rows = []
    for cache, case, rep in product(p["cache"], p["cases"], range(p["reps"])):
        for m in (
            p["exact"]
            if (rep + p["cases"].index(case)) % 2 == 0
            else reversed(p["exact"])
        ):
            rows.append(
                dict(
                    cache=cache,
                    rep=rep,
                    **trial(case, m, warm=cache == "warm", length=p["length"]),
                )
            )
    data = dict(
        plan=fingerprint(p),
        engine=p["engine"],
        series="H1-H3",
        checks=checks,
        rows=rows,
    )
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
        data = load(args.output)
        print(json.dumps(audit(data, p)))
    else:
        parser.error("Informe --output")


if __name__ == "__main__":
    main()
