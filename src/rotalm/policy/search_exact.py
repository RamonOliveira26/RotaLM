"""Referência exata de vizinhos por cosseno com distribuição de inclusão."""

from collections import defaultdict
from dataclasses import asdict, dataclass
from math import isfinite, sqrt
from time import perf_counter_ns
from typing import Iterable
from rotalm.core.identity import canonical, fingerprint
from rotalm.data.splits import Split

Vector = tuple[tuple[int, float], ...]


@dataclass(frozen=True)
class Corpus:
    model: str
    revision: str
    dimension: int
    experts: int
    layer: int
    phase: str
    horizon: int
    split_hash: str
    seed: int
    normalization: str = "l2"


@dataclass(frozen=True)
class Pair:
    sample: str
    cut: int
    target: int
    vector: Vector
    observed: tuple[int, ...]


@dataclass(frozen=True)
class Profile:
    id: str
    vector: Vector
    probabilities: tuple[float, ...]
    support: int


@dataclass(frozen=True)
class Result:
    neighbors: tuple[tuple[str, float], ...]
    probabilities: tuple[float, ...]
    candidates: int
    duration_ns: int
    bytes_index: int
    support: int
    fallback: bool = False


def unit(vector: Vector, dim: int) -> Vector:
    if len(dict(vector)) != len(vector) or any(
        not 0 <= i < dim or not isfinite(v) or v < 0 for i, v in vector
    ):
        raise ValueError("Coordenada inválida")
    norm = sqrt(sum(v * v for _, v in vector))
    if not isfinite(norm):
        raise ValueError("Norma inválida")
    return tuple(sorted((i, v / norm) for i, v in vector if v))


def build(meta: Corpus, split: Split, pairs: Iterable[Pair]) -> tuple[Profile, ...]:
    if (
        split.digest != meta.split_hash
        or meta.horizon < 1
        or meta.normalization != "l2"
        or meta.phase not in ("prefill", "decode")
        or min(meta.experts, meta.dimension) < 1
    ):
        raise ValueError("Corpus incompatível")
    allowed = split.ids("calibration")
    groups: dict[Vector, dict[str, list[tuple[int, ...]]]] = defaultdict(
        lambda: defaultdict(list)
    )
    for pair in pairs:
        if pair.sample not in allowed or pair.target - pair.cut != meta.horizon:
            raise ValueError("Partição ou horizonte inválido")
        ids = pair.observed
        if (
            not ids
            or min(ids) < 0
            or max(ids) >= meta.experts
            or len(set(ids)) != len(ids)
        ):
            raise ValueError("Grupo inválido")
        vector = unit(pair.vector, meta.dimension)
        if vector:
            groups[vector][pair.sample].append(ids)
    profiles = []
    for vector, requests in groups.items():
        counts = [0.0] * meta.experts
        for key in sorted(requests):
            rows = requests[key]
            for group in rows:
                for i in group:
                    counts[i] += 1 / (len(rows) * len(requests))
        profiles.append(
            Profile(
                fingerprint(vector),
                vector,
                tuple(min(1.0, v) for v in counts),
                len(requests),
            )
        )
    return tuple(sorted(profiles, key=lambda p: p.id))


class Exact:
    def __init__(self, meta: Corpus, profiles: tuple[Profile, ...]):
        self.meta = meta
        self.records = {p.id: p for p in profiles}
        if len(self.records) != len(profiles):
            raise ValueError("IDs duplicados")
        self.bytes = len(canonical([asdict(meta), [asdict(p) for p in profiles]]))

    def query(
        self, vector: Vector, meta: Corpus, k: int, minimum: float = 0.0
    ) -> Result:
        start = perf_counter_ns()
        return self.refine(vector, meta, k, minimum, self.records, start, False)

    def refine(
        self,
        vector: Vector,
        meta: Corpus,
        k: int,
        minimum: float,
        candidates: Iterable[str],
        start: int,
        fallback: bool,
    ) -> Result:
        if self.meta != meta or k < 1 or not 0 <= minimum <= 1:
            raise ValueError("Consulta incompatível")
        query = dict(unit(vector, meta.dimension))
        scores = []
        checked = 0
        if query:
            for key in candidates:
                checked += 1
                score = min(
                    1.0, sum(v * query.get(i, 0.0) for i, v in self.records[key].vector)
                )
                if score > 0 and score >= minimum:
                    scores.append((key, score))
        best = tuple(sorted(scores, key=lambda r: (-r[1], r[0]))[:k])
        total = sum(v for _, v in best)
        probabilities = (
            tuple(
                sum(score * self.records[key].probabilities[j] for key, score in best)
                / total
                for j in range(meta.experts)
            )
            if total
            else ()
        )
        support = sum(self.records[key].support for key, _ in best)
        return Result(
            best,
            probabilities,
            checked,
            perf_counter_ns() - start,
            self.bytes,
            support,
            fallback,
        )
