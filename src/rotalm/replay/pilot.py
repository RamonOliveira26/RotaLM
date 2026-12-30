"""Recontagem independente por frequência e fila de recência."""

from collections import Counter, OrderedDict
from dataclasses import dataclass
from typing import Any
import numpy as np
from rotalm.data.e1 import Sample
from rotalm.policy.profiles import Profiles
from rotalm.replay.warmup import windows


@dataclass(frozen=True)
class Totals:
    global_hits: int
    task_hits: int
    cold_hits: int
    demands: int
    warm_loads: int


def first_difference(a: Sample, b: Sample) -> tuple[int, ...] | None:
    if a.ids.shape != b.ids.shape:
        raise ValueError("Dimensões incompatíveis")
    mismatch = np.argwhere(a.ids != b.ids)
    if not len(mismatch):
        return None
    step, layer, slot = map(int, mismatch[0])
    return (
        a.prompt,
        a.first + step,
        layer,
        slot,
        int(a.ids[step, layer, slot]),
        int(b.ids[step, layer, slot]),
    )


def recount(
    samples: list[Sample], capacity: int, experts: int = 256
) -> dict[int, Totals]:
    counts: dict[tuple[str | None, int], Counter[int]] = {}
    own: dict[tuple[int, int], Counter[int]] = {}
    for s in samples:
        for layer, tokens in enumerate(s.ids.transpose(1, 0, 2)):
            cnt = Counter(tokens.flatten().tolist())
            own[s.prompt, layer] = cnt
            for label in (None, s.task):
                counts.setdefault((label, layer), Counter()).update(cnt)
    result = {}
    for s in samples:
        fixed = [0, 0]
        cold = warm = 0
        for layer, tokens in enumerate(s.ids.transpose(1, 0, 2)):
            cnt = own[s.prompt, layer]
            for i, label in enumerate((None, s.task)):
                other = counts[label, layer] - cnt
                if not other:
                    raise ValueError("Sem calibração")
                rank = sorted(range(experts), key=lambda j: (-other[j], j))[:capacity]
                fixed[i] += sum(cnt[j] for j in rank)
            empty: OrderedDict[int, None] = OrderedDict()
            primed: OrderedDict[int, None] = OrderedDict.fromkeys(reversed(rank))
            warm += len(primed)
            for group in tokens.tolist():
                cold += sum(item in empty for item in group)
                warm += sum(item not in primed for item in group)
                for cache in (empty, primed):
                    for item in group:
                        if item in cache:
                            cache.move_to_end(item)
                        else:
                            cache[item] = None
                            if len(cache) > capacity:
                                cache.popitem(last=False)
        result[s.prompt] = Totals(fixed[0], fixed[1], cold, int(s.ids.size), warm)
    return result


def calculate(s: Sample, profiles: Profiles, capacity: int) -> Totals:
    task = profiles.fixed(s.prompt, capacity, "task_diagnostic")
    n = s.ids.shape[0]
    return Totals(
        profiles.fixed(s.prompt, capacity, "global").hits,
        task.hits,
        windows(s, capacity, lengths=(n,))[0].hits,
        int(s.ids.size),
        windows(s, capacity, task, capacity, (n,))[0].loads,
    )


def compare(samples: list[Sample], capacity: int, experts: int = 256) -> dict[str, Any]:
    expected = recount(samples, capacity, experts)
    profiles = Profiles(samples, experts)
    for s in samples:
        actual = calculate(s, profiles, capacity)
        if actual != expected[s.prompt]:
            raise ValueError(
                f"Divergência em pedido {s.prompt}, B={capacity}: {actual} vs {expected[s.prompt]}"
            )
    return {
        key: sum(getattr(value, key) for value in expected.values())
        for key in Totals.__annotations__
    }
