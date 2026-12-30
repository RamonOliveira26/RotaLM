from dataclasses import replace
import pytest
from rotalm.bench.verdict import Checks, verdict
from rotalm.bench.statistics import analyze, Pair


def test_rules():
    c = Checks("H1", True, True, True, parity=True)

    def report(b=80, q=90):
        return analyze(
            [Pair(str(i), str(i), 0, 100, b, 90, q) for i in range(5)], resamples=100
        )

    def status(checks, data):
        return verdict(checks, data, [])["status"]

    assert status(c, report()) == "sustentada"
    assert status(c, report(95)) == status(c, report(100)) == "inconclusiva"
    assert status(c, report(110)) == "degradada"
    assert status(replace(c, hardware=False), report()) == "pendente"
    assert status(replace(c, parity=False), report()) == "inválida"
    assert (
        status(replace(c, failures=("controle sem memória",)), report()) == "inválida"
    )
    assert status(replace(c, within_budget=False), report()) == "inválida"
    assert status(c, {"hits": 100}) == "inconclusiva"
    h2 = replace(c, hypothesis="H2", reference_useful=True)
    assert status(h2, report(q=85)) == "degradada"
    assert status(h2, report(q=88)) == "inconclusiva"
    assert status(h2, report(q=89)) == "sustentada"
    with pytest.raises(ValueError):
        status(c, {"gain_pct": {"ci": [9, 1]}})


def test_failure_details():
    row = verdict(
        Checks("H1", True, True, True),
        {},
        [
            {"id": "a", "failed": True, "before_generation": True},
            {"id": "b", "gain_pct": -10},
        ],
    )
    assert row["before_generation"] == ["a"] and row["control_wins"] == ["b"]
    assert row["recommendation"] == "manter controle"
