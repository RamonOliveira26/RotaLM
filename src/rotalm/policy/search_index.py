"""Índice invertido para candidatos com refinamento exato."""

from dataclasses import asdict
import json
from pathlib import Path
from time import perf_counter_ns
from typing import Any

from rotalm.core.identity import canonical, fingerprint
from rotalm.policy.search_exact import Exact, Corpus, Profile, Result, Vector, unit


class Indexed(Exact):
    def __init__(
        self,
        meta: Corpus,
        profiles: tuple[Profile, ...],
        *,
        cap: int = 64,
        small: int = 16,
    ):
        start = perf_counter_ns()
        super().__init__(meta, profiles)
        if cap < 1 or small < 0:
            raise ValueError("Limites inválidos")
        self.cap, self.small = cap, small
        self.postings: dict[int, list[tuple[str, float]]] = {}
        for profile in profiles:
            for coord, value in profile.vector:
                self.postings.setdefault(coord, []).append((profile.id, value))
        self.coordinates = len(self.postings)
        self.queries = self.fallbacks = 0
        self.bytes = len(canonical(self.payload()))
        self.build_ns = perf_counter_ns() - start

    @property
    def fallback_rate(self) -> float | None:
        return self.fallbacks / self.queries if self.queries else None

    def query(
        self, vector: Vector, meta: Corpus, k: int, minimum: float = 0.0
    ) -> Result:
        start = perf_counter_ns()
        scores: dict[str, float] = {}
        for i, value in unit(vector, meta.dimension):
            posting = self.postings.get(i, [])
            if len(posting) * 10 > len(self.records) * 9:
                continue
            for key, weight in posting:
                scores[key] = scores.get(key, 0) + value * weight
        fallback = len(self.records) <= self.small or len(scores) < k or k > self.cap
        self.queries += 1
        self.fallbacks += int(fallback)
        keys = (
            list(self.records)
            if fallback
            else sorted(scores, key=lambda i: (-scores[i], i))[: self.cap]
        )
        return self.refine(vector, meta, k, minimum, keys, start, fallback)

    def payload(self) -> dict[str, Any]:
        return {
            "schema_version": 1,
            "meta": asdict(self.meta),
            "cap": self.cap,
            "small": self.small,
            "profiles": [asdict(p) for p in self.records.values()],
            "postings": {str(i): values for i, values in self.postings.items()},
        }

    def save(self, path: Path) -> str:
        data = self.payload()
        digest = fingerprint(data)
        with path.open("xb") as f:
            f.write(canonical({"sha256": digest, "index": data}))
        return digest

    @classmethod
    def restore(cls, path: Path, meta: Corpus, digest: str) -> "Indexed":
        try:
            envelope = json.loads(path.read_bytes())
            data = envelope["index"]
            if (
                digest != fingerprint(data)
                or digest != envelope["sha256"]
                or data["meta"] != asdict(meta)
                or data["schema_version"] != 1
            ):
                raise ValueError("Índice incompatível")
            profiles = tuple(
                Profile(
                    p["id"],
                    tuple((i, v) for i, v in p["vector"]),
                    tuple(p["probabilities"]),
                    p["support"],
                )
                for p in data["profiles"]
            )
            result = cls(meta, profiles, cap=data["cap"], small=data["small"])
            if fingerprint(result.payload()) != digest:
                raise ValueError("Listas divergentes")
            return result
        except (KeyError, TypeError, ValueError) as exc:
            raise ValueError("Índice inválido") from exc
