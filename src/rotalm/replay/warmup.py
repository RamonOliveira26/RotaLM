"""Janelas cumulativas e custo lógico de inicialização por pedido."""

from dataclasses import dataclass
from rotalm.data.e1 import Sample
from rotalm.policy.profiles import Fixed


@dataclass(frozen=True)
class Window:
    requested: int
    observed: int
    demands: int
    hits: int
    misses: int
    initial: int
    loads: int
    unused: int


def windows(
    sample: Sample,
    capacity: int,
    profile: Fixed | None = None,
    p: int = 0,
    lengths: tuple[int, ...] = (8, 32, 256),
) -> list[Window]:
    n, layers, k = sample.ids.shape
    if (
        not n
        or not lengths
        or min(lengths) < 1
        or capacity < 1
        or not 0 <= p <= capacity
        or (
            p
            and (
                profile is None
                or profile.kind != "task_diagnostic"
                or profile.rank.shape[0] != layers
                or profile.rank.shape[1] < p
            )
        )
    ):
        raise ValueError("Pré-carga inválida")
    ends = {min(length, n) for length in lengths}
    hits = dict.fromkeys(ends, 0)
    used = dict.fromkeys(ends, 0)
    initial = p * layers
    for layer in range(layers):
        order = profile.rank[layer, :p].tolist() if p and profile else []
        if len(set(order)) != p:
            raise ValueError("Perfil duplicado")
        # True identifica uma pré-carga original ainda sem uso.
        cache = dict.fromkeys(reversed(order), True)
        hit_count = consumed = 0
        for index, group in enumerate(sample.ids[: max(ends), layer].tolist(), 1):
            for expert in group:
                if expert in cache:
                    hit_count += 1
                    consumed += int(cache[expert])
            for expert in group:
                cache.pop(expert, None)
                cache[expert] = False
                if len(cache) > capacity:
                    del cache[next(iter(cache))]
            if index in ends:
                hits[index] += hit_count
                used[index] += consumed
    result = []
    for length in lengths:
        end = min(length, n)
        count = end * layers * k
        missed = count - hits[end]
        result.append(
            Window(
                length,
                end,
                count,
                hits[end],
                missed,
                initial,
                initial + missed,
                initial - used[end],
            )
        )
    return result
