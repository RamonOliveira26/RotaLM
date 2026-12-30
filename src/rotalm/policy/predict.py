"""Probabilidade de inclusão por especialista. A soma esperada é K."""

from dataclasses import dataclass
from math import isfinite, isclose
from time import perf_counter_ns
from typing import Any
from rotalm.policy.history import History
from rotalm.policy.search_exact import Corpus, Result


@dataclass(frozen=True)
class Forecast:
    layer: int
    phase: str
    horizon: int
    cut: int
    probabilities: tuple[float, ...]
    sources: tuple[tuple[str, float], ...]
    duration_ns: int

    def top(self, p: int) -> tuple[int, ...]:
        if p < 1:
            raise ValueError("P inválido")
        return tuple(
            sorted(
                range(len(self.probabilities)),
                key=lambda j: (-self.probabilities[j], j),
            )[:p]
        )


def predict(
    meta: Corpus,
    history: History,
    k: int,
    profile: Result | None = None,
    *,
    mix: tuple[float, float, float] = (1 / 3, 1 / 3, 1 / 3),
    support: int = 1,
    smoothing: float = 0.1,
) -> Forecast:
    start = perf_counter_ns()
    if (
        not isclose(sum(mix), 1)
        or len(mix) != 3
        or min(mix) < 0
        or not 0 <= smoothing <= 1
        or not 1 <= k <= meta.experts
        or support < 1
        or meta.experts != history.experts
        or meta.horizon != history.horizon
        or meta.phase not in ("prefill", "decode")
    ):
        raise ValueError("Parâmetros de previsão inválidos")
    e = meta.experts
    cut = history.snapshot(meta.layer)
    raw: dict[str, tuple[float, ...]] = {}
    if profile and profile.support >= support and profile.probabilities:
        raw["context"] = profile.probabilities
    if cut.group and cut.phase == meta.phase:
        freq = dict(cut.frequencies)
        mass = sum(freq.values())
        raw["history"] = tuple(k * freq.get(j, 0) / mass for j in range(e))
        n, counts = history.successors(meta.layer, cut.group)
        if n >= support:
            raw["transition"] = tuple(counts.get(j, 0) / n for j in range(e))
    for values in raw.values():
        if (
            len(values) != e
            or not isclose(sum(values), k, abs_tol=1e-6)
            or any(not isfinite(v) or v < 0 or v > 1 + 1e-9 for v in values)
        ):
            raise ValueError("Massa de inclusão inválida")
    weights = dict(zip(("context", "history", "transition"), mix, strict=True))
    denominator = sum(weights[key] for key in raw)
    sources = tuple(
        (key, weights[key] / denominator) for key in raw if weights[key] > 0
    )
    probs = (
        tuple(
            min(
                1.0,
                (1 - smoothing) * sum(raw[key][i] * w for key, w in sources)
                + smoothing * k / e,
            )
            for i in range(e)
        )
        if sources
        else ()
    )
    cost = perf_counter_ns() - start + (profile.duration_ns if profile else 0)
    return Forecast(
        meta.layer, meta.phase, meta.horizon, history.seq, probs, sources, cost
    )


def evaluate(events: list[tuple[Forecast, tuple[int, ...]]], p: int) -> dict[str, Any]:
    if not events or p < 1:
        raise ValueError("Amostra ou P inválido")
    selected = covered = needed = points = abstain = 0
    error = 0.0
    bins = [[0.0, 0.0, 0.0] for _ in range(10)]
    for forecast, group in events:
        if not forecast.probabilities:
            abstain += 1
            continue
        top = forecast.top(p)
        selected += len(top)
        covered += len(set(group).intersection(top))
        needed += len(group)
        for i, prob in enumerate(forecast.probabilities):
            hit = int(i in group)
            error += (prob - hit) ** 2
            points += 1
            cell = bins[min(int(prob * 10), 9)]
            cell[0] += 1
            cell[1] += prob
            cell[2] += hit
    return {
        "precision": covered / selected if selected else None,
        "coverage": covered / needed if needed else None,
        "brier": error / points if points else None,
        "abstention": abstain / len(events),
        "calibration": [
            (n, a / n, b / n) if n else (0, None, None) for n, a, b in bins
        ],
        "duration_ns": sum(f.duration_ns for f, _ in events),
    }
