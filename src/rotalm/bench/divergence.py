"""Análise de desenvolvimento fora da janela de geração."""

from collections.abc import Callable, Iterable
from dataclasses import dataclass, replace
from math import isfinite
from typing import Any
import numpy as np
from rotalm.core.errors import DomainError
from rotalm.model.backend import GenerationRequest
from rotalm.runtime.native import Native
from rotalm.bench.parity import Snapshot


@dataclass(frozen=True)
class Difference:
    step: int
    max_error: float
    same_top: bool
    js: float
    omitted: float


def difference(step: int, a: Any, b: Any, omitted: float) -> Difference:
    x, y = np.asarray(a, dtype=np.float64), np.asarray(b, dtype=np.float64)
    if (
        x.shape != y.shape
        or x.ndim != 1
        or not x.size
        or not np.isfinite(x).all()
        or not np.isfinite(y).all()
        or not 0 <= omitted <= 1
    ):
        raise DomainError("INTEGRITY")

    def soft(v: Any) -> Any:
        with np.errstate(over="ignore", under="ignore"):
            p = np.exp(v - v.max())
        return p / p.sum()

    p, q = soft(x), soft(y)

    def kl(r: Any) -> float:
        keep = r > 0
        return float(np.sum(r[keep] * np.log(2 * (r[keep] / (p[keep] + q[keep])))))

    return Difference(
        step,
        float(np.max(np.abs(x - y))),
        bool(x.argmax() == y.argmax()),
        max(0.0, (kl(p) + kl(q)) / 2),
        omitted,
    )


def fixed(
    ref: Snapshot,
    trial: Snapshot,
    omitted: Iterable[float],
    limit: float,
    *,
    timed: bool = False,
) -> dict[str, Any]:
    if timed or not isfinite(limit) or limit < 0:
        raise DomainError("CONFIG")
    masses = list(omitted)
    expected = {f"{i}.logits" for i in range(len(masses))}
    if not masses or any(
        {k for k in data if k.endswith(".logits")} != expected for data in (ref, trial)
    ):
        raise DomainError("INTEGRITY")
    rows = []
    first = None
    for step, mass in enumerate(masses):
        key = f"{step}.logits"
        row = difference(step, ref[key], trial[key], mass)
        rows.append(row)
        if first is None and row.max_error > 0:
            first = step
        if row.js > limit:
            break
    stopped = rows[-1].js > limit
    return dict(
        steps=rows,
        first=first,
        agreement=sum(r.same_top for r in rows) / len(rows),
        status="failed" if stopped else "pass",
        failure="js_limit" if stopped else None,
        stop_step=rows[-1].step if stopped else None,
    )


def free(
    a: tuple[int, ...], b: tuple[int, ...], end_a: str, end_b: str
) -> dict[str, Any]:
    mismatch = next((i for i, (x, y) in enumerate(zip(a, b)) if x != y), None)
    if mismatch is None and len(a) != len(b):
        mismatch = min(len(a), len(b))
    return dict(
        same=a == b,
        first=mismatch,
        lengths=(len(a), len(b)),
        same_end=end_a == end_b,
        eos=(end_a == "eos", end_b == "eos"),
    )


def restart_exact(
    factory: Callable[[], Native], request: GenerationRequest
) -> tuple[int, ...]:
    engine = factory()
    if (
        engine.model is not None
        or engine.past is not None
        or engine.request
        or engine.generated
        or engine.capabilities.select
    ):
        raise DomainError("CONFIG")
    try:
        engine.open()
        return tuple(
            int(e.token)
            for e in engine.stream(replace(request, selection=False, dispatch=False))
            if e.token is not None
        )
    finally:
        engine.close()
