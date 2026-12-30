"""Comparação global por passagem. Adaptação de SpecMD §4.2."""

import json
from argparse import Namespace
from collections.abc import Iterable
from typing import Any
from rotalm.core.errors import DomainError
from rotalm.core.analysis import routes
from rotalm.model.registry import state_root
from rotalm.storage.catalog import Catalog

Group = tuple[int, int, tuple[int, ...]]
EXAMPLE: tuple[Group, ...] = (
    (0, 0, (0,)),
    (0, 1, (0,)),
    (1, 0, (1,)),
    (1, 1, (1,)),
    (2, 0, (2,)),
    (2, 1, (0,)),
)


def simulate(groups: Iterable[Group], slots: int, policy: str) -> dict[str, Any]:
    if not 1 <= slots <= 8192 or policy not in ("lru", "least-stale-adapted"):
        raise ValueError
    live: dict[tuple[int, int], tuple[int, int]] = {}
    tick = hits = 0
    last = (-1, -1)
    for cycle, layer, experts in groups:
        if (
            min(cycle, layer) < 0
            or (cycle, layer) < last
            or not experts
            or len(set(experts)) != len(experts)
            or min(experts) < 0
        ):
            raise ValueError("Ordem ou grupo inválido")
        last = cycle, layer
        keys = [(layer, i) for i in experts]
        hits += sum(k in live for k in keys)
        for key in keys:
            tick += 1
            if key not in live and len(live) == slots:
                if policy == "lru":
                    oldest = min(live, key=lambda k: live[k][1])
                else:
                    oldest = min(
                        live, key=lambda k: (live[k][0] == cycle, k[0], live[k][1])
                    )
                del live[oldest]
            live[key] = (cycle, tick)
    if not tick:
        raise ValueError("Sem rotas")
    return dict(
        policy=policy,
        slots=slots,
        demands=tick,
        hits=hits,
        misses=tick - hits,
        resident=sorted(live),
    )


def compare_groups(
    groups: Iterable[Group], capacities: list[int]
) -> list[dict[str, Any]]:
    rows = list(groups)
    if not capacities or len(capacities) > 16:
        raise ValueError
    return [
        simulate(rows, b, p) for b in capacities for p in ("lru", "least-stale-adapted")
    ]


def command(args: Namespace) -> int:
    try:
        groups = list(EXAMPLE)
        if args.run:
            db = Catalog(state_root().parent)
            groups = [
                (r["step"], r["layer"], tuple(r["experts"]))
                for r in routes(db, args.run)
            ]
        print(
            json.dumps(
                dict(
                    mode="simulation",
                    source_run=args.run,
                    global_cache=compare_groups(groups, args.slots),
                )
            )
        )
        return 0
    except (DomainError, ValueError, KeyError, TypeError):
        print("Informe rotas em ordem de passagem e capacidade válida.")
        return 2
