"""Seleção por massa efetiva, com escala preservada."""

from collections import Counter, defaultdict
from collections.abc import Iterable
from math import fsum, isfinite
from typing import Any
from rotalm.policy.selection import SelectionRequest, SelectionDecision
from rotalm.core.errors import DomainError


def total(req: SelectionRequest) -> float:
    if any(w < 0 or not isfinite(w) for w in req.weights):
        raise DomainError("INTEGRITY")
    try:
        return fsum(req.weights)
    except OverflowError as error:
        raise DomainError("INTEGRITY") from error


def integral(req: SelectionRequest, reason: str) -> SelectionDecision:
    total(req)
    # Entradas já validadas. O ramo exato não recopia pesos ou identificadores.
    return SelectionDecision.model_construct(
        request=req, kept=req.ids, weights=req.weights, retained=1.0, reason=reason
    )


def select(req: SelectionRequest) -> SelectionDecision:
    mass = total(req)
    n = len(req.ids)
    if not req.experimental or req.tau == 1:
        return integral(req, "exact")
    if not req.supported:
        return integral(req, "unsupported")
    if n == 1:
        return integral(req, "single")
    if not mass:
        return integral(req, "zero")
    order = sorted(range(n), key=lambda j: -req.weights[j])
    for count in range(req.k_min, n):
        part = fsum(req.weights[j] for j in order[:count])
        if part / mass < req.tau:
            continue
        if req.weights[order[count - 1]] == req.weights[order[count]]:
            return integral(req, "tie")
        chosen = sorted(order[:count])
        return SelectionDecision(
            request=req,
            kept=tuple(req.ids[j] for j in chosen),
            weights=tuple((req.weights[j] / part) * mass for j in chosen),
            retained=part / mass,
            reason="mass",
        )
    return integral(req, "all_required")


def distribution(decisions: Iterable[SelectionDecision]) -> dict[int, dict[str, Any]]:
    layers: dict[int, list[SelectionDecision]] = defaultdict(list)
    for row in decisions:
        layers[row.request.layer].append(row)
    return {
        layer: dict(
            executed=dict(Counter(len(r.kept) for r in rows)),
            omitted_fraction=fsum(1 - r.retained for r in rows) / len(rows),
            reasons=dict(Counter(r.reason for r in rows)),
        )
        for layer, rows in layers.items()
    }
