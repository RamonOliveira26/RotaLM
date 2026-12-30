"""Agregação hierárquica pareada com reamostragem de famílias."""

from collections import defaultdict
from dataclasses import dataclass
from math import isfinite
from statistics import fmean
from typing import Any
import numpy as np


@dataclass(frozen=True)
class Pair:
    family: str
    prompt: str
    repetition: int
    control: float | None
    treatment: float | None
    quality_a: float | None = None
    quality_b: float | None = None


def analyze(
    rows: list[Pair],
    *,
    seed: int = 17,
    resamples: int = 10000,
    comparisons: int = 1,
    minimum: int = 5,
) -> dict[str, Any]:
    if resamples < 1 or comparisons < 1 or minimum < 2:
        raise ValueError("Parâmetros inválidos")
    keys = set()
    prompts: dict[tuple[str, str], list[Pair]] = defaultdict(list)
    incomplete = 0
    labels: dict[str, str] = {}
    for p in rows:
        key = (p.family, p.prompt, p.repetition)
        if key in keys or labels.setdefault(p.prompt, p.family) != p.family:
            raise ValueError("Par repetido ou família divergente")
        keys.add(key)
        if p.control is None or p.treatment is None:
            incomplete += 1
            continue
        if any(not isfinite(v) or v < 0 for v in (p.control, p.treatment)) or any(
            q is not None and (not isfinite(q) or not 0 <= q <= 100)
            for q in (p.quality_a, p.quality_b)
        ):
            raise ValueError("Métrica inválida")
        prompts[p.family, p.prompt].append(p)
    units: dict[str, list[dict[str, float]]] = defaultdict(list)
    for (family, prompt), group in sorted(prompts.items()):
        a = fmean(p.control for p in group if p.control is not None)
        b = fmean(p.treatment for p in group if p.treatment is not None)
        effects = {"control": a, "treatment": b, "delta": b - a}
        if a:
            effects["gain_pct"] = 100 * (a - b) / a
        if b:
            effects["speedup"] = a / b
        quality = [
            p.quality_b - p.quality_a
            for p in group
            if p.quality_a is not None and p.quality_b is not None
        ]
        if len(quality) == len(group):
            effects["quality_pp"] = fmean(quality)
        units[family].append(effects)
    n = len(units)
    viable = n >= minimum and incomplete == 0
    report: dict[str, Any] = dict(
        families=n,
        prompts=len(prompts),
        missing=incomplete,
        pairs=len(rows),
        seed=seed,
        resamples=resamples,
        comparisons=comparisons,
        minimum=minimum,
        method="linear",
        status="descriptive" if viable else "inconclusive",
    )
    alpha = 0.025 / comparisons
    for metric in (
        "control",
        "treatment",
        "delta",
        "gain_pct",
        "speedup",
        "quality_pp",
    ):
        if not n or any(metric not in d for values in units.values() for d in values):
            report[metric] = None
            continue
        vector = np.asarray(
            [fmean(d[metric] for d in values) for values in units.values()]
        )
        lo, hi = np.quantile(vector, [0.5, 0.95], method="linear")
        interval = None
        if viable:
            rng = np.random.default_rng(seed)
            estimates = []
            for i in range(0, resamples, 128):
                draws = rng.integers(n, size=(min(128, resamples - i), n))
                estimates.extend(vector[draws].mean(axis=1))
            interval = np.quantile(
                estimates, [alpha, 1 - alpha], method="linear"
            ).tolist()
        report[metric] = dict(
            mean=float(vector.mean()), p50=float(lo), p95=float(hi), ci=interval
        )
    if report["gain_pct"] is None:
        report["status"] = "inconclusive"
    return report
