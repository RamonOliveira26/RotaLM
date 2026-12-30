"""Contrastes com o mesmo caso e orçamento, sem compartilhar trajetórias."""

from dataclasses import dataclass
from itertools import product
from typing import Any, Literal, cast
from time import perf_counter_ns
from rotalm.core.identity import fingerprint
from rotalm.policy.context import Encoder
from rotalm.model.paged_granite import Paged
from rotalm.model.backend import GenerationRequest
from rotalm.runtime.contextual import Contextual
from rotalm.runtime.sparse_execution import SparseDispatcher

Selection = Literal["full", "mass", "conditional"]
Cache = Literal["lru", "observe", "contextual"]
DESIGN = tuple(
    product(("full", "mass", "conditional"), ("lru", "observe", "contextual"))
)


@dataclass(frozen=True)
class Cell:
    execution: Selection
    policy: Cache
    pair: str
    protocol: str
    elapsed_ns: int
    reads: int
    executed: int
    decision_ns: int
    classification_ns: int
    index_bytes: int
    status: str = "pass"


def contrasts(rows: list[Cell]) -> dict[str, Any]:
    cells = {(c.execution, c.policy): c for c in rows}
    if (
        len(cells) != len(rows)
        or set(cells) != set(DESIGN)
        or len({(c.pair, c.protocol) for c in rows}) != 1
    ):
        raise ValueError("Desenho incompleto ou par incompatível")
    if any(
        min(
            c.elapsed_ns,
            c.reads,
            c.executed,
            c.decision_ns,
            c.classification_ns,
            c.index_bytes,
        )
        < 0
        for c in rows
    ):
        raise ValueError("Métrica negativa")
    invalid = [(c.execution, c.policy, c.status) for c in rows if c.status != "pass"]
    if invalid:
        return dict(invalid=invalid, effects=None)
    effects = {}
    for name in (
        "elapsed_ns",
        "reads",
        "executed",
        "decision_ns",
        "classification_ns",
        "index_bytes",
    ):

        def metric(execution: Selection, policy: Cache) -> int:
            return int(getattr(cells[execution, policy], name))

        base = metric("full", "lru")
        search = metric("full", "observe") - base
        traffic = metric("full", "contextual") - metric("full", "observe")
        selection = metric("mass", "lru") - base
        conditional = metric("conditional", "lru") - metric("mass", "lru")
        combined = metric("mass", "contextual") - base
        effects[name] = dict(
            search=search,
            traffic=traffic,
            selection=selection,
            conditional=conditional,
            interaction=combined - selection - search - traffic,
        )
    return dict(invalid=[], effects=effects)


def measure_cell(
    engine: Paged, request: GenerationRequest, text: str, pair: str
) -> tuple[Cell, tuple[int, ...]]:
    """Um trabalhador por célula. Impressão do protocolo exclui o tratamento."""
    d = engine.dispatch
    control = d.control
    if (
        not isinstance(control, Contextual)
        or engine.model is not None
        or control.trace.seq
    ):
        raise ValueError("Exige motor contextual novo")
    selection = isinstance(d, SparseDispatcher)
    if request.selection != selection or not request.dispatch:
        raise ValueError("Intervenção incompatível")
    arm: Selection = d.settings.execution if isinstance(d, SparseDispatcher) else "full"
    policy = cast(Cache, control.strategy)
    common = fingerprint(
        [
            d.store.pack.identity,
            engine.precision,
            engine.device,
            engine.cache,
            engine.eos,
            engine.pool.limit,
            engine.pool.layers,
            engine.pool.slots,
            request.tokens,
            request.max_new_tokens,
            text,
        ]
    )
    classifier = Encoder().encode(text)
    if isinstance(d, SparseDispatcher):
        d.context = classifier.labels[0] if len(classifier.labels) == 1 else "unknown"
        d.confidence = classifier.confidence
    try:
        engine.open()
        control.bind(engine.model, text)
        begin = perf_counter_ns()
        output = tuple(
            int(e.token) for e in engine.stream(request) if e.token is not None
        )
        elapsed = perf_counter_ns() - begin
        return Cell(
            arm,
            policy,
            pair,
            common,
            elapsed + classifier.duration_ns,
            d.store.stats.logical_bytes,
            sum(w.pairs for w in d.work),
            sum(s.elapsed_ns for s in control.decisions),
            classifier.duration_ns,
            sum(idx.bytes for idx in control.indexes.values()),
            "degraded" if control.failed else "pass",
        ), output
    finally:
        engine.close()
