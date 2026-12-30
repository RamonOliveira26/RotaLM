"""Referências de substituição, com desempate determinístico."""

from collections.abc import Iterable, Mapping
from random import Random
from typing import Literal

Eviction = Literal["lru", "lfu", "fifo", "random", "none"]


def victim(
    policy: Eviction,
    available: Iterable[int],
    accesses: Mapping[int, int],
    random: Random,
) -> int:
    if policy in ("lru", "fifo"):
        return next(iter(available))
    if policy == "lfu":
        return min(
            enumerate(available),
            key=lambda entry: (accesses.get(entry[1], 0), entry[0], entry[1]),
        )[1]
    if policy == "random":
        return random.choice(sorted(available))
    raise ValueError("Política inválida")


def lru_counts(
    groups: Iterable[Iterable[int]], capacity: int, initial: Iterable[int] = ()
) -> tuple[int, ...]:
    """Contagem rápida com ordem de inserção do dict e consulta simultânea."""
    cache = dict.fromkeys(initial)
    if capacity < 1 or len(cache) > capacity:
        raise ValueError("Capacidade inválida")
    hits = []
    for row in groups:
        group = tuple(row)
        hits.append(sum(i in cache for i in group))
        for i in group:
            cache.pop(i, None)
            cache[i] = None
            if len(cache) > capacity:
                del cache[next(iter(cache))]
    return tuple(hits)
