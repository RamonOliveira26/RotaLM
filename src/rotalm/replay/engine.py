"""Simulação por requisição. Nenhum relógio ou contador representa hardware."""

from collections import Counter, deque
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass, field
from typing import Any
from random import Random
from rotalm.policy.eviction import Eviction, victim
from rotalm.core.identity import derive


@dataclass(frozen=True)
class Budget:
    slots: int | None = None
    size_bytes: int | None = None
    bypass: bool = False

    def __post_init__(self) -> None:
        limits = [v for v in (self.slots, self.size_bytes) if v is not None]
        if len(limits) != 1 or type(limits[0]) is not int or limits[0] < 1:
            raise ValueError("Escolha um limite positivo")


@dataclass(frozen=True)
class Prefix:
    tick: int
    layer: int
    ready: tuple[int, ...]
    history: tuple[tuple[int, ...], ...]


@dataclass(frozen=True)
class Load:
    event_id: str
    expert: int
    reason: str
    estimated_bytes: int


@dataclass(frozen=True)
class Decision:
    prefix: Prefix
    requested: tuple[int, ...]
    hits: tuple[int, ...]
    misses: tuple[int, ...]
    evicted: tuple[int, ...]
    after: tuple[int, ...]
    loads: tuple[Load, ...]
    used_bytes: int
    prediction: tuple[int, ...]
    waiting: tuple[int, ...]
    used_slots: int


@dataclass
class Layer:
    ready: dict[int, int] = field(default_factory=dict)
    reserved: dict[int, int] = field(default_factory=dict)
    protected: set[int] = field(default_factory=set)
    history: deque[tuple[int, ...]] = field(default_factory=lambda: deque(maxlen=64))
    accesses: Counter[int] = field(default_factory=Counter)

    def usage(self) -> int:
        return sum(self.ready.values()) + sum(self.reserved.values())


class Replay:
    def __init__(
        self,
        budget: Budget,
        *,
        policy: Eviction = "lru",
        seed: int = 42,
        size: Callable[[int, int], int] = lambda l_idx, e: 64,
        predict: Callable[[Prefix], tuple[int, ...]] = lambda prefix: (),
    ) -> None:
        if policy not in ("lru", "lfu", "fifo", "random", "none"):
            raise ValueError("Política desconhecida")
        self.policy = policy
        self.seed = seed
        self.random = Random(seed)
        self.budget = budget
        self.size = size
        self.predict = predict
        self.layers: dict[int, Layer] = {}
        self.request: tuple[str, str] | None = None
        self.tick = 0

    def _fits(self, state: Layer, size: int) -> bool:
        if self.budget.slots is not None:
            return len(state.ready) + len(state.reserved) < self.budget.slots
        return state.usage() + size <= (self.budget.size_bytes or 0)

    def reserve(self, layer: int, expert: int) -> bool:
        state = self.layers.setdefault(layer, Layer())
        size = self.size(layer, expert)
        if (
            self.policy == "none"
            or size <= 0
            or expert in state.ready
            or expert in state.reserved
            or not self._fits(state, size)
        ):
            return False
        state.reserved[expert] = size
        return True

    def complete(self, layer: int, expert: int) -> None:
        state = self.layers[layer]
        state.ready[expert] = state.reserved.pop(expert)

    def step(self, layer: int, group: tuple[int, ...]) -> Decision:
        if not group or len(group) != len(set(group)) or min(group) < 0:
            raise ValueError("Grupo inválido")
        state = self.layers.setdefault(layer, Layer())
        prefix = Prefix(self.tick, layer, tuple(state.ready), tuple(state.history))
        prediction = self.predict(prefix)
        hits = tuple(i for i in group if i in state.ready)
        misses = tuple(i for i in group if i not in state.ready)
        sizes = {i: self.size(layer, i) for i in group}
        if any(type(v) is not int or v < 1 for v in sizes.values()):
            raise ValueError("Tamanho inválido")
        if (
            self.budget.size_bytes
            and not self.budget.bypass
            and max(sizes.values()) > self.budget.size_bytes
        ):
            raise ValueError("Especialista acima do limite")
        evicted = []
        loads = []
        pending = set(state.reserved)
        # A consulta terminou. Agora aplique a ordem de recência a uma cópia transacional.
        previous = state
        state = Layer(
            previous.ready.copy(),
            previous.reserved.copy(),
            previous.protected,
            previous.history,
            previous.accesses.copy(),
        )
        if self.policy in ("lru", "lfu"):
            for i in hits:
                state.ready.pop(i)
        for i in group:
            size = sizes[i]
            state.accesses[i] += 1
            if i in pending:
                state.reserved.pop(i)
            oversized = (
                self.budget.size_bytes is not None and size > self.budget.size_bytes
            )
            if i in misses and i not in pending:
                loads.append(
                    Load(
                        f"{self.tick}-{layer}-{i}",
                        i,
                        "bypass" if oversized else "demand",
                        size,
                    )
                )
            if oversized or self.policy == "none" or i in state.ready:
                continue
            while not self._fits(state, size):
                choices = [v for v in state.ready if v not in state.protected]
                if not choices:
                    raise ValueError("Memória reservada ou protegida")
                removed = victim(self.policy, choices, state.accesses, self.random)
                evicted.append(removed)
                del state.ready[removed]
            state.ready[i] = size
        self.layers[layer] = state
        state.history.append(group)
        self.tick += 1
        return Decision(
            prefix,
            group,
            hits,
            misses,
            tuple(evicted),
            tuple(state.ready),
            tuple(loads),
            state.usage(),
            prediction,
            tuple(i for i in group if i in pending),
            len(state.ready) + len(state.reserved),
        )

    def run(self, rows: Iterable[dict[str, Any]]) -> Iterator[Decision]:
        for row in rows:
            key = row["run_id"], row["request_id"]
            if self.request != key:
                self.layers.clear()
                self.request = key
                self.random.seed(derive(self.seed, key[1]))
            yield self.step(row["layer"], tuple(row["experts"]))
