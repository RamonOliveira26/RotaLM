"""Limiar congelado por contexto, sem acesso à resposta."""

from math import log, fsum
from pathlib import Path
from time import perf_counter_ns
from typing import Literal, Self
from pydantic import BaseModel, ConfigDict, Field, model_validator
from rotalm.core.identity import fingerprint
from rotalm.policy.context import RULES
from rotalm.policy.mass import integral, select, total
from rotalm.policy.selection import SelectionRequest, SelectionDecision


class Rule(BaseModel):
    model_config = ConfigDict(
        frozen=True, strict=True, extra="forbid", allow_inf_nan=False
    )
    label: str
    low: float = Field(ge=0, lt=1)
    high: float = Field(gt=0, le=1)
    phase: Literal["prefill", "decode"]
    layers: tuple[int, ...]
    support: int = Field(gt=0)
    tau: float = Field(gt=0, le=1)
    entropy_max: float = Field(ge=0, le=1)
    min_gap: float = Field(ge=0, le=1)

    @model_validator(mode="after")
    def check(self) -> Self:
        if (
            self.label not in RULES
            or self.low >= self.high
            or not self.layers
            or min(self.layers) < 0
        ):
            raise ValueError("Regra inválida")
        return self


class FrozenTable(BaseModel):
    model_config = ConfigDict(frozen=True, strict=True, extra="forbid")
    model_revision: str = Field(min_length=1)
    calibration_id: str = Field(min_length=1)
    minimum: int = Field(gt=0)
    rules: tuple[Rule, ...]

    @model_validator(mode="after")
    def check(self) -> Self:
        for i, r in enumerate(self.rules):
            if r.support < self.minimum:
                raise ValueError("Suporte insuficiente")
            for other in self.rules[:i]:
                if (
                    (r.label, r.phase) == (other.label, other.phase)
                    and set(r.layers).intersection(other.layers)
                    and max(r.low, other.low) < min(r.high, other.high)
                ):
                    raise ValueError("Faixas conflitantes")
        return self

    def save(self, path: Path) -> str:
        with path.open("x", encoding="utf-8") as stream:
            stream.write(self.model_dump_json())
        return fingerprint(self.model_dump())

    @classmethod
    def restore(cls, path: Path, digest: str) -> Self:
        table = cls.model_validate_json(path.read_bytes())
        if fingerprint(table.model_dump()) != digest:
            raise ValueError("Tabela modificada")
        return table


class Gate:
    def __init__(self, revision: str, table: FrozenTable | None = None):
        if table and revision != table.model_revision:
            raise ValueError("Modelo divergente")
        self.table = table
        self.revision = revision
        self.calls = self.full = self.elapsed_ns = 0

    def decide(self, req: SelectionRequest) -> SelectionDecision:
        start = perf_counter_ns()
        try:
            result = self._choose(req)
            self.calls += 1
            self.full += int(len(result.kept) == len(req.ids))
            return result
        finally:
            self.elapsed_ns += perf_counter_ns() - start

    @property
    def full_rate(self) -> float | None:
        return self.full / self.calls if self.calls else None

    def _choose(self, req: SelectionRequest) -> SelectionDecision:
        if req.execution != "conditional":
            return select(req)
        n = len(req.ids)
        if n == 1:
            return integral(req, "single")
        if not req.supported:
            return integral(req, "unsupported")
        if req.context not in RULES:
            return integral(req, "unknown")
        if not self.table:
            return integral(req, "no_table")
        for r in self.table.rules:
            if (
                r.phase != req.phase
                or r.label != req.context
                or req.layer not in r.layers
                or not (
                    r.low <= req.confidence < r.high or req.confidence == r.high == 1
                )
            ):
                continue
            mass = total(req)
            if not mass:
                return integral(req, "zero")
            p = sorted((w / mass for w in req.weights), reverse=True)
            entropy = -fsum(w * log(w) for w in p if w) / log(n)
            if entropy > r.entropy_max:
                return integral(req, "entropy")
            result = select(req.model_copy(update={"tau": r.tau}))
            m = len(result.kept)
            if m < n and p[m - 1] - p[m] < r.min_gap:
                return integral(req, "gap")
            return result
        return integral(req, "no_rule")
