import json
import os
from collections.abc import Mapping
from pathlib import Path
from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field, PositiveInt, model_validator


class Settings(BaseModel):
    model_config = ConfigDict(
        extra="forbid", strict=True, frozen=True, allow_inf_nan=False
    )
    schema_version: int = Field(default=1, ge=1, le=1)
    device: Literal["cpu", "cuda"] = "cpu"
    precision: Literal["fp32", "bf16"] = "fp32"
    source: Literal["synthetic", "public_trace", "local_trace", "live_model"] = (
        "synthetic"
    )
    mode: Literal["simulation", "instrumented", "timed"] = "simulation"
    policy: Literal["native", "lru", "lfu", "fifo", "random", "none", "contextual"] = (
        "lru"
    )
    seed: int = Field(default=42, ge=0, lt=2**63)
    layers: PositiveInt = 1
    experts: PositiveInt = 4
    top_k: PositiveInt = 2
    capacity: PositiveInt | None = 2
    budget_bytes: PositiveInt | None = None
    expert_bytes: PositiveInt | None = None
    context: PositiveInt = 512
    max_new_tokens: PositiveInt = 16
    sampling: Literal["greedy", "sample"] = "greedy"
    temperature: float = Field(default=1.0, gt=0)
    execution: Literal["full", "mass", "conditional"] = "full"
    experimental: bool = False

    @model_validator(mode="before")
    @classmethod
    def migrate(cls, value: object) -> object:
        if (
            isinstance(value, dict)
            and value.get("policy") == "selection"
            and "execution" not in value
        ):
            return {
                "mode": "instrumented",
                **value,
                "policy": "lru",
                "execution": "mass",
            }
        return value

    k_min: PositiveInt = 1
    tau: float = Field(default=1.0, gt=0, le=1)
    repetitions: PositiveInt = 1
    paired_with: Literal["lru", "native"] | None = None

    @model_validator(mode="after")
    def compatible(self) -> Self:
        if not self.k_min <= self.top_k <= self.experts:
            raise ValueError("K incompatível")
        if self.max_new_tokens >= self.context:
            raise ValueError("Reserve espaço para a entrada")
        if self.capacity is not None and self.capacity > self.experts:
            raise ValueError("Capacidade acima da camada")
        if self.policy == "native":
            if self.capacity is not None or self.budget_bytes is not None:
                raise ValueError("Execução nativa sem limite de especialistas")
        elif (self.capacity is None) == (self.budget_bytes is None):
            raise ValueError("Escolha uma capacidade ou um orçamento")
        if (
            self.budget_bytes
            and self.expert_bytes
            and self.budget_bytes < self.expert_bytes
        ):
            raise ValueError("Nenhum especialista cabe no orçamento")
        if self.experimental != (self.execution != "full") or (
            not self.experimental and self.tau != 1
        ):
            raise ValueError("Seleção requer adesão experimental")
        if self.experimental and (
            self.policy not in ("lru", "contextual")
            or self.mode == "simulation"
            or self.device != "cpu"
            or self.precision != "fp32"
        ):
            raise ValueError("Seleção exige despacho paginado CPU FP32")
        if self.source in ("public_trace", "local_trace") and self.mode != "simulation":
            raise ValueError("Traço só admite simulação")
        if self.source == "live_model" and self.mode == "simulation":
            raise ValueError("Modelo ativo exige medição")
        if self.paired_with == self.policy and not self.experimental:
            raise ValueError("Par sem contraste")
        return self

    def canonical(self) -> str:
        return json.dumps(
            self.model_dump(), sort_keys=True, separators=(",", ":"), allow_nan=False
        )


def resolve(
    path: Path | None = None,
    *,
    env: Mapping[str, str] | None = None,
    overrides: Mapping[str, object] | None = None,
    devices: tuple[str, ...] = ("cpu",),
) -> Settings:
    data = json.loads(path.read_text(encoding="utf-8")) if path else {}
    if not isinstance(data, dict):
        raise ValueError("Esperado um objeto JSON")
    environment = os.environ if env is None else env
    for key in ("device", "seed", "max_new_tokens"):
        value = environment.get("ROTALM_" + key.upper())
        if value is not None:
            data[key] = value if key == "device" else json.loads(value)
    data.update(overrides or {})
    settings = Settings.model_validate(data)
    if settings.device not in devices:
        raise ValueError("Dispositivo indisponível. Execute rotalm doctor.")
    return settings
