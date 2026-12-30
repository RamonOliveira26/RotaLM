"""Auditoria somente com biblioteca padrão e observações públicas."""

import argparse
import json
import hashlib
from pathlib import Path
from collections import defaultdict
from math import isclose
from statistics import fmean
from typing import Any

Row = dict[str, Any]


def digest(v: Any) -> str:
    return hashlib.sha256(
        json.dumps(
            v, ensure_ascii=False, sort_keys=True, separators=(",", ":")
        ).encode()
    ).hexdigest()


def audit(path: Path) -> tuple[str, list[Row]]:
    envelope = json.loads(path.read_bytes())
    data = envelope["data"]
    if digest(data) != envelope["sha256"]:
        raise ValueError("Soma divergente")
    exact = data["series"] == "H1-H3"
    group: dict[tuple[str, ...], list[Row]] = defaultdict(list)
    for row in data["rows"]:
        if row["tokens"] != 8 or row["failed"] or row["diagnostic"]:
            raise ValueError("Medição inválida")
        key: tuple[str, ...] = (
            (row["case"], row["cache"], row["mode"])
            if exact
            else (row["case"], row["arm"])
        )
        group[key].append(row)
    if len(group) != (16 if exact else 8) or len(data["rows"]) != 48:
        raise ValueError("Perda ou duplicação")
    table: list[Row] = []
    for key, rows in sorted(group.items()):
        selected = rows if exact else [r for r in rows if r["forced"]]
        if len(selected) != 3 or {r["rep"] for r in selected} != {0, 1, 2}:
            raise ValueError("Repetição divergente")
        fields = (
            [
                "ttft_ns",
                "tpot_ns",
                "decision_ns",
                "search_ns",
                "read_bytes",
                "waste",
                "rss",
            ]
            if exact
            else ["tpot_ns", "pairs", "read_bytes", "rss"]
        )
        means = {k: fmean(r[k] for r in selected) for k in fields}
        if exact:
            result = dict(case=key[0], cache=key[1], mode=key[2], **means)
        else:
            reference = group[key[0], "lru"]
            free = {r["rep"]: r["output"] for r in rows if not r["forced"]}
            if set(free) != {0, 1, 2}:
                raise ValueError("Trajetória ausente")
            omit = sum(r["pairs"] for r in reference if r["forced"]) - sum(
                r["pairs"] for r in selected
            )
            same = sum(
                r["output"] == free[r["rep"]] for r in reference if not r["forced"]
            )
            result = dict(
                case=key[0], arm=key[1], omitted=omit, identical=same, **means
            )
        table.append(result)
    if not exact:
        for a in table:
            a["dominated_cost"] = any(
                (
                    b["case"] == a["case"]
                    and b["pairs"] <= a["pairs"]
                    and b["tpot_ns"] <= a["tpot_ns"]
                    and (b["pairs"], b["tpot_ns"]) != (a["pairs"], a["tpot_ns"])
                )
                for b in table
            )
    expected = data["summary"]
    for row in table:
        if (
            sum(
                all(
                    isclose(v, b[k], rel_tol=1e-12) if type(v) is float else v == b[k]
                    for k, v in row.items()
                )
                for b in expected
            )
            != 1
        ):
            raise ValueError("Quadro divergente")
    if len(expected) != len(table):
        raise ValueError("Tabela incompleta")
    return data["plan"], table


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("directory", type=Path)
    p.add_argument("output", type=Path)
    args = p.parse_args()
    plan, exact = audit(args.directory / "h1-h3.json")
    other, selection = audit(args.directory / "h2.json")
    if plan != other:
        raise ValueError("Planos incompatíveis")
    with args.output.open("x", encoding="utf8") as f:
        json.dump(dict(plan=plan, exact=exact, selection=selection), f, indent=2)
    print("96 observações, 24 linhas conferidas", plan)


if __name__ == "__main__":
    main()
