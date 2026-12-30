"""Regra pré-especificada. Decisão científica separada de recomendação."""

from dataclasses import dataclass
from math import isfinite
from typing import Any, Literal


@dataclass(frozen=True)
class Checks:
    hypothesis: Literal["H1", "H2", "H3"]
    hardware: bool
    compatible: bool
    within_budget: bool
    parity: bool | None = None
    reference_useful: bool | None = None
    failures: tuple[str, ...] = ()
    pending: tuple[str, ...] = ()
    gain_margin: float = 5.0
    loss_margin: float = 2.0
    scope: str = "local"


def verdict(
    checks: Checks, analysis: dict[str, Any], cases: list[dict[str, Any]]
) -> dict[str, Any]:
    c = checks
    if not all(isfinite(x) and x >= 0 for x in (c.gain_margin, c.loss_margin)):
        raise ValueError("Margem inválida")

    def decide(status: str, reason: str) -> dict[str, Any]:
        return dict(
            hypothesis=c.hypothesis,
            scope=c.scope,
            status=status,
            reason=reason,
            recommendation="avaliar no escopo medido"
            if status == "sustentada"
            else "manter controle",
            gain_margin_pct=c.gain_margin,
            quality_margin_pp=c.loss_margin,
            metrics=analysis,
            failures=c.failures,
            missing=c.pending,
            cases=cases,
            control_wins=[
                r["id"]
                for r in cases
                if r.get("gain_pct") is not None and r["gain_pct"] < 0
            ],
            before_generation=[r["id"] for r in cases if r.get("before_generation")],
        )

    if (
        not c.compatible
        or c.failures
        or analysis.get("missing")
        or any(r.get("failed") for r in cases)
    ):
        return decide("inválida", "Há falhas ou pares incompatíveis.")
    if c.hypothesis == "H1" and c.parity is False:
        return decide("inválida", "IDs, rotas ou logits divergentes.")
    if not c.within_budget:
        return decide("inválida", "Orçamento excedido.")
    if not c.hardware or c.pending:
        return decide("pendente", "Falta verificação no ambiente requerido.")
    if c.hypothesis == "H1" and c.parity is None:
        return decide("pendente", "Falta verificar paridade.")

    def interval(name: str) -> tuple[float, float] | None:
        estimate = analysis.get(name)
        if not estimate or not estimate.get("ci"):
            return None
        low, high = estimate["ci"]
        if not isfinite(low) or not isfinite(high) or low > high:
            raise ValueError("Intervalo inválido")
        return low, high

    if c.hypothesis == "H2":
        q = interval("quality_pp")
        if not c.reference_useful or not q:
            return decide(
                "inconclusiva", "Referência ou precisão de qualidade insuficiente."
            )
        if q[1] < -c.loss_margin:
            return decide(
                "degradada", "O intervalo aponta perda de qualidade além da margem."
            )
        if q[0] <= -c.loss_margin:
            return decide("inconclusiva", "Não inferioridade não demonstrada.")
    gain = interval("gain_pct")
    if not gain or analysis.get("status") == "inconclusive":
        return decide("inconclusiva", "Faltam famílias ou intervalo de ganho.")
    if gain[1] < 0:
        return decide("degradada", "O controle foi mais rápido no escopo observado.")
    if gain[0] <= c.gain_margin:
        return decide("inconclusiva", "O limite inferior não supera a margem.")
    return decide("sustentada", "Critérios satisfeitos somente no escopo declarado.")
