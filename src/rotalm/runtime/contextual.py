"""Decisões causais da política contextual no ciclo de inferência CPU."""

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from time import perf_counter_ns as now
from typing import Any
from rotalm.core.identity import fingerprint
from rotalm.policy.context import Encoder, RULES
from rotalm.policy.history import History
from rotalm.policy.search_index import Indexed
from rotalm.policy.predict import predict
from rotalm.policy.planner import Planner, Cost
from rotalm.runtime.prefetch_cpu import Prefetch
from rotalm.runtime.dispatch_cpu import Dispatcher


@dataclass(frozen=True)
class Decision:
    point: str
    step: int
    layer: int
    cut: int
    version: str | None
    labels: tuple[str, ...]
    neighbors: tuple[str, ...]
    choices: tuple[int, ...]
    reason: str
    elapsed_ns: int
    empty_ns: int


class Contextual(Prefetch):
    def __init__(
        self,
        mode: str,
        history: History,
        k: int,
        indexes: dict[tuple[str, int], Indexed],
        costs: dict[int, Cost],
        planner: Planner,
        deadline_ms: float,
        *,
        sync: bool = False,
    ):
        if (
            mode not in ("contextual", "observe", "lru")
            or not 1 <= k <= history.experts
            or history.seq
        ):
            raise ValueError("Configuração contextual inválida")
        super().__init__(max(1, planner.p), sync=sync or mode != "contextual")
        self.strategy = mode
        self.trace = history
        self.k = k
        self.indexes = indexes
        self.versions = {
            key: fingerprint(index.payload()) for key, index in indexes.items()
        }
        self.costs = costs
        self.planner = planner
        self.deadline = deadline_ms
        self.decisions: list[Decision] = []
        self.labels: tuple[str, ...] = ()
        self.step = -1

    def bind(self, model: Any, text: str) -> None:
        if self.handles or self.owner is None:
            raise ValueError("Vínculo inválido")

        def begin(module: Any, args: Any) -> None:
            self.step += 1
            self.decide(
                0,
                "input" if self.step == 0 else "between",
                text if self.step == 0 else None,
            )

        def hook(layer: int) -> Any:
            def ahead(module: Any, args: Any) -> None:
                self.decide(layer, "layer")

            return ahead

        self.handles.append(model.register_forward_pre_hook(begin))
        for i, block in enumerate(model.model.layers[:-1]):
            self.handles.append(block.register_forward_pre_hook(hook(i + 1)))

    def decide(self, layer: int, point: str, text: str | None = None) -> None:
        begin = now()
        if self.failed:
            self.strategy = "lru"
        try:
            self._decide(layer, point, text)
        except (ValueError, KeyError, IndexError, OSError, MemoryError):
            self.strategy = "lru"
            self.failed += 1
            self.decisions.append(
                Decision(
                    point,
                    self.step,
                    layer,
                    self.trace.seq,
                    None,
                    self.labels,
                    (),
                    (),
                    "prediction_failed",
                    now() - begin,
                    0,
                )
            )

    def _decide(self, layer: int, point: str, text: str | None) -> None:
        start = now()
        phase = "prefill" if self.step == 0 else "decode"
        idx = self.indexes.get((phase, layer))
        empty = now() - start
        reason = "off"
        choices: tuple[int, ...] = ()
        neighbors: tuple[str, ...] = ()
        if self.strategy != "lru":
            if text is not None:
                self.labels = Encoder().encode(text).labels
            reason = "no_index"
            if idx:
                meta = idx.meta
                if (
                    meta.revision,
                    meta.phase,
                    meta.layer,
                    meta.experts,
                    meta.horizon,
                ) != (
                    self.d.revision,
                    phase,
                    layer,
                    self.trace.experts,
                    self.trace.horizon,
                ) or meta.dimension != 3 * self.trace.layers * meta.experts + len(
                    RULES
                ):
                    raise ValueError("Índice incompatível")
                vec = self.trace.snapshot(layer).vector(meta.experts)
                for i, label in enumerate(RULES):
                    if label in self.labels:
                        vec[meta.dimension - len(RULES) + i] = 1.0
                result = idx.query(tuple(sorted(vec.items())), meta, 3)
                neighbors = tuple(n for n, _ in result.neighbors)
                forecast = predict(meta, self.trace, self.k, result)
                reason = "insufficient"
                if forecast.probabilities:
                    pool = self.d.pool
                    with pool.lock:
                        resident = frozenset(
                            key.expert for key in pool.entries if key.layer == layer
                        )
                    room = pool.limit // self.trace.layers
                    plan = self.planner.plan(
                        forecast,
                        self.costs,
                        available=room,
                        deadline_ms=self.deadline,
                        resident=resident,
                        fixed_ms=(now() - start) / 1e6,
                    )
                    choices = tuple(c.expert for c in plan.copies)
                    reason = plan.reason if self.costs else "uncalibrated"
                    if self.strategy == "contextual":
                        self.plan(layer, choices)
        self.decisions.append(
            Decision(
                point,
                self.step,
                layer,
                self.trace.seq,
                self.versions.get((phase, layer)),
                self.labels,
                neighbors,
                choices,
                reason,
                now() - start,
                empty,
            )
        )

    @contextmanager
    def batch(self, d: Dispatcher, layer: int, requested: list[int]) -> Iterator[None]:
        with super().batch(d, layer, requested):
            yield
        self.trace.observe(
            "prefill" if self.step == 0 else "decode",
            self.step,
            layer,
            d.native_group or tuple(requested[-self.k :]),
        )
