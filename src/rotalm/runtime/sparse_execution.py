"""Filtra pares antes da reserva e do agrupamento físico em CPU."""

from collections import Counter
from importlib import import_module
from time import perf_counter_ns as now
from typing import Any
from rotalm.config.schema import Settings
from rotalm.core.errors import DomainError
from rotalm.model.backend import Capabilities, GenerationRequest, OutputEvent
from rotalm.model.paged_granite import Paged
from rotalm.policy.context_gate import Gate
from rotalm.policy.selection import (
    SelectionRequest,
    SelectionDecision,
    validate_backend,
)
from rotalm.runtime.dispatch_cpu import Dispatcher
from rotalm.runtime.prefetch_cpu import Prefetch


class SparseDispatcher(Dispatcher):
    def __init__(
        self,
        base: Dispatcher,
        settings: Settings,
        gate: Gate,
        context: str,
        confidence: float,
    ):
        super().__init__(base.store, base.pool, base.control)
        if self.revision != gate.revision or not settings.experimental:
            raise DomainError("CONFIG")
        self.gate = gate
        self.context = context
        self.confidence = confidence
        self.settings = settings
        self.positions: Counter[int] = Counter()
        self.decisions: list[SelectionDecision] = []
        self.rebuild_ns = 0
        self.read_blocks: set[tuple[int, int]] = set()

    def loader(self, key: Any, dest: memoryview, stage: memoryview) -> None:
        super().loader(key, dest, stage)
        self.read_blocks.add((key.layer, key.expert))

    def grouped(
        self,
        layer: int,
        x: Any,
        sorted_ids: Any,
        batch: Any,
        gates: Any,
        requested: list[int],
        order: Any,
    ) -> Any:
        torch = import_module("torch")
        cfg = self.settings
        k = cfg.top_k
        if (
            len(requested) != x.shape[1] * k
            or not torch.isfinite(gates).all()
            or (gates < 0).any()
        ):
            raise DomainError("INTEGRITY")
        start = now()
        previous = self.gate.elapsed_ns
        natural = torch.empty_like(gates)
        natural[order] = gates
        active = torch.zeros_like(gates, dtype=torch.bool)
        corrected = natural.clone()
        keep: list[int] = []
        initial = self.positions[layer]
        for i, weights in enumerate(natural.reshape(-1, k).tolist()):
            group = tuple(requested[i * k : (i + 1) * k])
            decision = self.gate.decide(
                SelectionRequest(
                    layer=layer,
                    position=initial + i,
                    phase="decode" if initial else "prefill",
                    ids=group,
                    weights=tuple(weights),
                    context=self.context,
                    confidence=self.confidence,
                    origin="synthetic" if cfg.source == "synthetic" else "live_model",
                    backend="paged_cpu",
                    experimental=True,
                    execution=cfg.execution,
                    tau=cfg.tau,
                    k_min=cfg.k_min,
                )
            )
            self.decisions.append(decision)
            keep.extend(decision.kept)
            for j, value in zip(decision.kept, decision.weights, strict=True):
                idx = i * k + group.index(j)
                active[idx] = True
                corrected[idx] = value
        self.native_group = tuple(requested[-k:])
        self.positions[layer] += x.shape[1]
        if len(keep) < len(requested):
            mask = active[order]
            sorted_ids, batch, gates, order = (
                sorted_ids[mask],
                batch[mask],
                corrected[order][mask],
                order[mask],
            )
        self.rebuild_ns += now() - start - (self.gate.elapsed_ns - previous)
        return super().grouped(layer, x, sorted_ids, batch, gates, keep, order)

    def counters(self) -> dict[str, int]:
        speculative = self.control.log if isinstance(self.control, Prefetch) else []
        return dict(
            tokens_by_layer=len(self.decisions),
            requested=sum(len(r.request.ids) for r in self.decisions),
            executed=sum(w.pairs for w in self.work),
            calls=sum(len(w.groups) for w in self.work),
            blocks=len(self.read_blocks),
            wasted_bytes=sum(t.size for t in speculative if not t.first),
            selection_ns=self.gate.elapsed_ns,
            rebuild_ns=self.rebuild_ns,
        )


class SparsePaged(Paged):
    capabilities = Capabilities(True, True, True, True)
    dispatch: SparseDispatcher

    def __init__(
        self,
        *args: Any,
        settings: Settings,
        gate: Gate,
        context: str = "unknown",
        confidence: float = 0.0,
        **kwargs: Any,
    ):
        validate_backend(settings, self.capabilities)
        super().__init__(*args, **kwargs)
        spec = self.inspect()
        if (settings.top_k, settings.experts, settings.layers) != (
            spec.layers[0].top_k,
            spec.layers[0].experts,
            len(spec.layers),
        ) or self.miniature != (settings.source == "synthetic"):
            raise DomainError("CONFIG")
        self.dispatch = SparseDispatcher(
            self.dispatch, settings, gate, context, confidence
        )

    def prefill(self, request: GenerationRequest) -> OutputEvent:
        if not request.dispatch or not request.selection or self.dispatch.decisions:
            raise DomainError("CONFIG")
        return super().prefill(request)
