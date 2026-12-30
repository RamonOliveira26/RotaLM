"""Prefixo observado por pedido. Não há referência ao iterador futuro."""

from collections import Counter, deque
from dataclasses import dataclass


@dataclass(frozen=True)
class Cut:
    seq: int
    phase: str
    position: int
    layer: int
    frequencies: tuple[tuple[int, float], ...]
    last: tuple[tuple[int, int], ...]
    group: tuple[int, ...]
    change: str | None

    def vector(self, experts: int) -> dict[int, float]:
        return {
            (3 * self.layer + {"input": 0, "prefill": 1, "decode": 2}[self.phase])
            * experts
            + i: v
            for i, v in self.frequencies
        }


class History:
    def __init__(
        self,
        layers: int,
        experts: int,
        decay: float = 0.8,
        horizon: int = 1,
        limit: int = 256,
    ):
        if (
            min(layers, experts, horizon, limit) < 1
            or not 0 < decay < 1
            or horizon > limit
        ):
            raise ValueError("Limite inválido")
        self.layers, self.experts, self.decay, self.horizon, self.limit = (
            layers,
            experts,
            decay,
            horizon,
            limit,
        )
        self.reset()

    def reset(self) -> None:
        self.seq = 0
        self.current = (-1, -1)
        self.cuts: dict[int, Cut] = {}
        self.groups: dict[tuple[int, int], tuple[int, ...]] = {}
        self.transitions: deque[tuple[str, int, tuple[int, ...], tuple[int, ...]]] = (
            deque(maxlen=self.limit)
        )

    def snapshot(self, layer: int) -> Cut:
        if not 0 <= layer < self.layers:
            raise ValueError("Camada inválida")
        return self.cuts.get(layer, Cut(0, "input", -1, layer, (), (), (), None))

    def observe(
        self,
        phase: str,
        position: int,
        layer: int,
        group: tuple[int, ...],
        *,
        change: str | None = None,
    ) -> Cut:
        old = self.snapshot(layer)
        if (
            phase not in ("decode", "prefill")
            or position < 0
            or (position, layer) <= self.current
            or not group
            or len(group) != len(set(group))
            or min(group) < 0
            or max(group) >= self.experts
            or change not in (None, "task_change")
        ):
            raise ValueError("Observação inválida ou fora de ordem")
        if change:
            self.transitions.clear()
            self.groups.clear()
            for key, cut in self.cuts.items():
                self.cuts[key] = Cut(
                    cut.seq,
                    cut.phase,
                    cut.position,
                    key,
                    tuple((i, v * 0.1) for i, v in cut.frequencies),
                    cut.last,
                    cut.group,
                    change,
                )
            old = self.snapshot(layer)
        decay = self.decay ** (position - old.position)
        freq = {i: v * decay for i, v in old.frequencies}
        last = dict(old.last)
        for i in group:
            freq[i] = freq.get(i, 0.0) + 1
            last[i] = position
        for mode, origin in [
            ("time", (position - self.horizon, layer)),
            ("layer", (position, layer - 1)),
        ]:
            if origin in self.groups:
                self.transitions.append((mode, layer, self.groups[origin], group))
        self.groups = {
            k: v for k, v in self.groups.items() if k[0] >= position - self.horizon
        }
        self.groups[position, layer] = group
        self.seq += 1
        self.current = position, layer
        result = Cut(
            self.seq,
            phase,
            position,
            layer,
            tuple(sorted(freq.items())),
            tuple(sorted(last.items())),
            group,
            change,
        )
        self.cuts[layer] = result
        return result

    def successors(
        self, layer: int, group: tuple[int, ...], mode: str = "time"
    ) -> tuple[int, dict[int, int]]:
        rows = [
            after
            for kind, target, before, after in self.transitions
            if (kind, target, before) == (mode, layer, group)
        ]
        return len(rows), dict(Counter(i for row in rows for i in row))
