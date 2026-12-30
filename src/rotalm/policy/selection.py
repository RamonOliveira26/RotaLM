"""Contrato de seleção opcional, independente da residência."""

from typing import Literal, Self
from pydantic import BaseModel, ConfigDict, Field, model_validator
from rotalm.model.backend import Capabilities
from rotalm.config.schema import Settings


class SelectionRequest(BaseModel):
    model_config = ConfigDict(
        frozen=True, strict=True, extra="forbid", allow_inf_nan=False
    )
    layer: int = Field(ge=0)
    position: int = Field(ge=0)
    phase: Literal["prefill", "decode"]
    ids: tuple[int, ...]
    weights: tuple[float, ...]
    context: str = "unknown"
    confidence: float = Field(default=0.0, ge=0, le=1)
    origin: Literal["live_model", "synthetic"]
    backend: Literal["paged_cpu"]
    supported: bool = True
    execution: Literal["full", "mass", "conditional"] = "full"
    experimental: bool = False
    tau: float = Field(default=1.0, gt=0, le=1)
    k_min: int = Field(default=1, ge=1)

    @model_validator(mode="after")
    def validate_group(self) -> Self:
        if (
            len(self.ids) != len(self.weights)
            or len(set(self.ids)) != len(self.ids)
            or self.k_min > len(self.ids)
            or min(self.ids) < 0
        ):
            raise ValueError("Grupo nativo inválido")
        if self.experimental != (self.execution != "full") or (
            not self.experimental and self.tau != 1
        ):
            raise ValueError("Seleção sem consentimento")
        return self


class SelectionDecision(BaseModel):
    model_config = ConfigDict(
        frozen=True, strict=True, extra="forbid", allow_inf_nan=False
    )
    request: SelectionRequest
    kept: tuple[int, ...]
    weights: tuple[float, ...]
    retained: float = Field(ge=0, le=1)
    reason: str = Field(min_length=1)

    @model_validator(mode="after")
    def validate_subset(self) -> Self:
        if (
            len(self.kept) != len(self.weights)
            or len(self.kept) < self.request.k_min
            or tuple(i for i in self.request.ids if i in self.kept) != self.kept
        ):
            raise ValueError("Subconjunto inválido")
        if self.kept != self.request.ids and (
            not self.request.experimental
            or not self.request.supported
            or self.request.tau == 1
        ):
            raise ValueError("Intervenção não autorizada")
        return self


def validate_backend(settings: Settings, caps: Capabilities) -> None:
    if settings.experimental and not (caps.generate and caps.dispatch and caps.select):
        raise ValueError("É necessário um despachante com seleção de projeções")
