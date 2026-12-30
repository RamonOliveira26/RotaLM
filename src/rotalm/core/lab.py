"""Configuração isolada das variantes interativas."""

from dataclasses import asdict
from pathlib import Path
from typing import Any
from rotalm.core.generation import Generate
from rotalm.core.errors import DomainError
from rotalm.config.schema import Settings
from rotalm.model.paged_granite import Paged
from rotalm.runtime.contextual import Contextual
from rotalm.runtime.sparse_execution import SparseDispatcher
from rotalm.model.backend import Capabilities
from rotalm.policy.context_gate import Gate
from rotalm.runtime.trace import Route


def provision(args: Generate, root: Path) -> Paged:
    from rotalm.bench.parity import paged
    from rotalm.bench.profiles import policy
    from rotalm.bench.unit import prepare

    mini = args.profile == "mini"
    if (
        args.policy not in ("lru", "contextual")
        or not args.capacity
        or (args.tau < 1 and not mini)
    ):
        raise DomainError("CONFIG")
    prepare(root, mini)
    engine = paged(root, mini, args.capacity)
    engine.eos = None
    try:
        if args.tau < 1:
            settings = Settings(
                mode="instrumented",
                layers=2,
                execution="mass",
                experimental=True,
                tau=args.tau,
                capacity=args.capacity,
            )
            engine.dispatch = SparseDispatcher(
                engine.dispatch,
                settings,
                Gate(engine.dispatch.revision),
                "unknown",
                0.0,
            )
            engine.capabilities = Capabilities(True, True, True, True)
        if args.policy == "contextual":
            engine.dispatch.control = policy(root, engine, "contextual")
        return engine
    except BaseException:
        engine.close()
        raise


def attach(engine: Any, args: Generate) -> None:
    control = engine.dispatch.control
    if isinstance(control, Contextual):
        control.bind(engine.model, args.text or "")


def enrich(
    engine: Any, routes: list[Route]
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    d = engine.dispatch
    ctrl = d.control
    rows = []
    for index, row in enumerate(routes):
        access = ctrl.events[row.step * len(engine.spec.layers) + row.layer]
        if access.layer != row.layer:
            raise DomainError("INTEGRITY")
        decision = d.decisions[index] if isinstance(d, SparseDispatcher) else None
        kept = decision.kept if decision else row.experts
        details = asdict(row)
        details.update(
            executed=kept,
            effective_weights=decision.weights if decision else row.weights,
            omitted=[j for j in row.experts if j not in kept],
            resident_before=access.before,
            hits=[j for j in kept if j in access.before],
        )
        if isinstance(ctrl, Contextual):
            details["prediction"] = [
                j
                for item in ctrl.decisions
                if item.step == row.step and item.layer == row.layer
                for j in item.choices
            ]
        if access.loads == len(set(access.misses)):
            loads = [j for j in kept if j in access.misses]
            details.update(
                demand_loads=loads,
                shared=[j for j in loads if access.misses.count(j) > 1],
                transfers=[
                    dict(
                        event_id=f"{row.step}.{row.layer}.{j}",
                        expert=j,
                        reason="demand",
                    )
                    for j in loads
                ],
            )
        rows.append(details)
    return rows, dict(
        read_bytes=engine.store.stats.logical_bytes,
        wait_ns=ctrl.wait_ns if isinstance(ctrl, Contextual) else None,
        copy_ns=sum(t.end - t.start for t in ctrl.log if t.end)
        if isinstance(ctrl, Contextual)
        else None,
        overlap_ns=ctrl.overlap_ns() if isinstance(ctrl, Contextual) else None,
        loads=sum(a.loads for a in ctrl.events),
        hits=sum(len(a.hits) for a in ctrl.events),
        demands=sum(len(a.hits) + len(a.misses) for a in ctrl.events),
        executed_pairs=sum(w.pairs for w in d.work),
        decision_ns=sum(item.elapsed_ns for item in ctrl.decisions)
        if isinstance(ctrl, Contextual)
        else None,
    )
