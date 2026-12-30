"""Planejamento exclusivamente a partir de informações disponíveis no corte."""

from dataclasses import dataclass, fields
import json
import math
from pathlib import Path
from time import perf_counter_ns
from rotalm.policy.predict import Forecast


@dataclass(frozen=True)
class Cost:
    size: int
    transfer_ms: float
    avoidable_ms: float
    waste_ms: float
    eviction_ms: float = 0
    decision_ms: float = 0

    def __post_init__(self) -> None:
        if (
            type(self.size) is not int
            or self.size < 1
            or any(
                not math.isfinite(getattr(self, f.name)) or getattr(self, f.name) < 0
                for f in fields(self)
            )
        ):
            raise ValueError("Custo inválido")


def table(path: Path, platform: str) -> dict[int, Cost]:
    data = json.loads(path.read_bytes())
    if data["platform"] != platform or data["unit"] != "ms":
        raise ValueError("Calibração incompatível")
    return {int(i): Cost(**values) for i, values in data["experts"].items()}


@dataclass(frozen=True)
class Copy:
    layer: int
    expert: int
    deadline_ms: float
    priority: float
    size: int
    benefit_ms: float


@dataclass(frozen=True)
class Plan:
    copies: tuple[Copy, ...]
    rejected: tuple[tuple[int, str], ...]
    reason: str
    benefit_ms: float
    duration_ns: int


class Planner:
    def __init__(self, p: int, traffic: int, concurrency: int):
        if min(p, traffic, concurrency) < 0:
            raise ValueError("Limite negativo")
        self.p, self.traffic, self.concurrency = p, traffic, concurrency
        self.pause = 0

    def feedback(self, wasted: int, issued: int) -> None:
        if not 0 <= wasted <= issued:
            raise ValueError("Contadores inválidos")
        if issued and wasted / issued > 0.75:
            self.pause = 2

    def plan(
        self,
        forecast: Forecast,
        costs: dict[int, Cost],
        *,
        available: int,
        deadline_ms: float,
        resident: frozenset[int] = frozenset(),
        protected: frozenset[int] = frozenset(),
        pending: frozenset[int] = frozenset(),
        used_traffic: int = 0,
        fixed_ms: float | None = None,
    ) -> Plan:
        start = perf_counter_ns()
        fixed = forecast.duration_ns / 1e6 if fixed_ms is None else fixed_ms
        if min(available, used_traffic) < 0 or not all(
            math.isfinite(x) and x >= 0 for x in (fixed, deadline_ms)
        ):
            raise ValueError("Orçamento inválido")
        if self.pause:
            self.pause -= 1
            return Plan((), (), "cooldown", 0, perf_counter_ns() - start)
        candidates = []
        rejected = []
        chosen: list[Copy] = []
        room = min(available, self.traffic - used_traffic)
        limit = min(self.p, self.concurrency - len(pending))
        for i, prob in enumerate(forecast.probabilities):
            if not 0 <= prob <= 1:
                raise ValueError("Probabilidade inválida")
            cost = costs.get(i)
            if i in protected:
                rejected.append((i, "protected"))
            elif i in resident or i in pending:
                rejected.append((i, "present"))
            elif cost is None:
                rejected.append((i, "uncalibrated"))
            elif cost.transfer_ms + fixed > deadline_ms:
                rejected.append((i, "late"))
            else:
                gain = (
                    prob * min(cost.avoidable_ms, cost.transfer_ms)
                    - (1 - prob) * cost.waste_ms
                    - cost.eviction_ms
                    - cost.decision_ms
                )
                if gain <= 0:
                    rejected.append((i, "cost"))
                else:
                    candidates.append(
                        Copy(
                            forecast.layer,
                            i,
                            deadline_ms,
                            gain / cost.size,
                            cost.size,
                            gain,
                        )
                    )
        for copy in sorted(candidates, key=lambda c: (-c.priority, c.expert)):
            if len(chosen) >= limit or copy.size > room:
                rejected.append((copy.expert, "budget"))
            else:
                chosen.append(copy)
                room -= copy.size
        net = sum(c.benefit_ms for c in chosen) - fixed
        reason = "positive"
        if not chosen:
            reason = "no_candidate"
        elif net <= 0:
            rejected.extend((c.expert, "fixed_cost") for c in chosen)
            chosen = []
            reason = "fixed_cost"
        return Plan(
            tuple(chosen),
            tuple(rejected),
            reason,
            max(net, 0.0),
            perf_counter_ns() - start,
        )
