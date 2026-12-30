"""Plano imutável de comparação. Apenas identificadores na prévia."""

from importlib.util import find_spec
import json
from pathlib import Path
import shutil
from typing import Literal, Any, Self
import psutil
from pydantic import BaseModel, ConfigDict, Field, PositiveInt, model_validator
from rotalm.config.schema import Settings
from rotalm.core.identity import canonical, fingerprint
from rotalm.core.hardware import granite
from rotalm.model.registry import REVISION, state_root


class Study(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", allow_inf_nan=False)
    settings: Settings
    stage: Literal["pilot", "validation", "confirmation"] = "pilot"
    cases: tuple[str, ...] = ("email-pt", "python-pt")
    families: tuple[str, ...] = ("email", "python")
    training: tuple[str, ...] = ("letter", "arithmetic")
    validation: tuple[str, ...] = ()
    reserved: tuple[str, ...] = ()
    cache: tuple[Literal["cold", "warm"], ...] = ("cold", "warm")
    index_id: str = "prefix-v1"
    profile_id: str = "public-v1"
    gain_pct: float = Field(default=5.0, ge=0, lt=100)
    quality_margin: float = Field(default=2.0, gt=0, le=100)
    max_exclusions: int = Field(default=0, ge=0)
    runs_limit: PositiveInt = 2000
    duration_limit_s: PositiveInt = 3600
    disk_limit_bytes: PositiveInt = 268435456
    memory_limit_bytes: PositiveInt = 1024**3
    prior_time_ms: PositiveInt | None = None
    prior_bytes: PositiveInt | None = None
    timeout_s: PositiveInt = 300
    threads: PositiveInt = 1
    detailed: bool = False

    @model_validator(mode="after")
    def validate_study(self) -> Self:
        s = self.settings
        if (
            s.paired_with != "lru"
            or s.policy not in ("lru", "contextual")
            or not s.capacity
            or s.device != "cpu"
            or s.precision != "fp32"
        ):
            raise ValueError("Controle incompatível")
        if s.source not in ("synthetic", "live_model") or (
            s.mode == "simulation" and (s.layers, s.experts, s.top_k) != (1, 4, 2)
        ):
            raise ValueError("Origem incompatível")
        if (
            not self.cases
            or len(set(self.cases)) != len(self.cases)
            or len(self.families) != len(self.cases)
            or not self.cache
            or len(set(self.cache)) != len(self.cache)
        ):
            raise ValueError("Casos inválidos")
        sets = [set(a) for a in (self.training, self.validation, self.reserved)]
        selected = set(self.families)
        if (
            any(a & b for i, a in enumerate(sets) for b in sets[:i])
            or selected & sets[0]
        ):
            raise ValueError("Vazamento de família")
        if self.stage == "confirmation":
            from rotalm.data.tasks import DEVELOPMENT

            if any(
                case in DEVELOPMENT or case.rsplit("-", 1)[0] in DEVELOPMENT
                for case in (*self.cases, *self.families, *self.reserved)
            ):
                raise ValueError("Exemplo de desenvolvimento em confirmação")
            if not selected <= sets[2] or not sets[1] or s.mode == "simulation":
                raise ValueError("Confirmação incompatível")
        elif self.stage == "validation":
            if not selected <= sets[1]:
                raise ValueError("Validação incompatível")
        elif selected & (sets[1] | sets[2]):
            raise ValueError("Piloto sobreposto")
        if (
            self.runs > self.runs_limit
            or self.runs > 100000
            or self.max_exclusions >= self.runs // 2
        ):
            raise ValueError("Quantidade inválida")
        if (
            self.prior_time_ms
            and self.prior_time_ms * self.runs > 1000 * self.duration_limit_s
        ):
            raise ValueError("Duração excedida")
        if self.prior_bytes and self.prior_bytes * self.runs > self.disk_limit_bytes:
            raise ValueError("Disco excedido")
        return self

    @property
    def runs(self) -> int:
        return 2 * len(self.cases) * len(self.cache) * self.settings.repetitions

    def pairs(self) -> list[dict[str, Any]]:
        pairs: list[dict[str, Any]] = []
        for cache in self.cache:
            for i, (case, family) in enumerate(
                zip(self.cases, self.families, strict=True)
            ):
                for rep in range(self.settings.repetitions):
                    order = "AB" if (i + rep + self.settings.seed) % 2 == 0 else "BA"
                    pairs.append(
                        dict(
                            id=len(pairs),
                            case=case,
                            family=family,
                            rep=rep,
                            cache=cache,
                            order=order,
                        )
                    )
        return pairs

    def payload(self) -> dict[str, Any]:
        s = self.settings
        model = (
            "manual-v1"
            if s.mode == "simulation"
            else ("tiny-17" if s.source == "synthetic" else REVISION)
        )
        return dict(
            version=1,
            study=self.model_dump(mode="json"),
            model=model,
            unit="family",
            families=len(set(self.families)),
            runs=self.runs,
            pairs=self.pairs(),
            warmups=2,
            order_seed=s.seed,
            control="full-lru",
            failure_rule="invalidate_incomplete",
            hypothesis="diagnostic"
            if s.mode == "simulation"
            else ("H2" if s.experimental else "H1"),
            primary="tpot_ns" if s.experimental else "ttft_ns",
            bootstrap=10000,
            correction="bonferroni",
            projected_ms=self.prior_time_ms * self.runs if self.prior_time_ms else None,
            projected_bytes=self.prior_bytes * self.runs if self.prior_bytes else None,
        )

    @property
    def digest(self) -> str:
        return fingerprint(self.payload())

    def freeze(self, path: Path) -> None:
        data = canonical(dict(plan=self.payload(), sha256=self.digest))
        if path.exists():
            if path.read_bytes() != data:
                raise ValueError("Plano já congelado")
            return
        with path.open("xb") as file:
            file.write(data)

    def blockers(self) -> list[str]:
        reasons = []
        s = self.settings
        free = psutil.virtual_memory().available
        if s.mode != "simulation":
            if any(
                not find_spec(name) for name in ("torch", "transformers", "safetensors")
            ):
                reasons.append("perfil CPU")
            if (
                s.source == "live_model"
                and not (state_root() / REVISION / "model.safetensors").is_file()
            ):
                reasons.append("pesos")
        need = (
            granite()["total"]
            if s.source == "live_model"
            else (128 if s.mode == "simulation" else 512) * 1024**2
        )
        if min(free, self.memory_limit_bytes) < need:
            reasons.append("RAM")
        if shutil.disk_usage(Path.cwd()).free < (self.prior_bytes or 4096) * self.runs:
            reasons.append("disco")
        return reasons


def read(path: Path) -> Study:
    value = json.loads(path.read_bytes())
    if "settings" in value:
        return Study.model_validate(value)
    return Study(settings=Settings.model_validate(value))


def preview(path: Path) -> int:
    try:
        study = read(path)
        print(
            json.dumps(
                dict(
                    plan=study.payload(), sha256=study.digest, blocked=study.blockers()
                ),
                ensure_ascii=False,
            )
        )
        return 0
    except (ValueError, TypeError, OSError):
        print("Plano inválido. Verifique controle, partições e limites.")
        return 2
