import pytest
from rotalm.policy.context_gate import Gate, Rule, FrozenTable
from rotalm.policy.selection import SelectionRequest
from rotalm.policy.context import Encoder


def test_gate(tmp_path):
    rule = Rule(
        label="code",
        low=0.8,
        high=1.0,
        phase="decode",
        layers=(0, 1),
        support=4,
        tau=0.65,
        entropy_max=0.9,
        min_gap=0.2,
    )

    def build(*rules):
        return FrozenTable(
            model_revision="r1", calibration_id="pilot", minimum=3, rules=rules
        )

    table = build(rule)
    path = tmp_path / "rules.json"
    digest = table.save(path)
    gate = Gate("r1", FrozenTable.restore(path, digest))
    req = SelectionRequest(
        layer=1,
        position=3,
        phase="decode",
        ids=(1, 0),
        weights=(0.9, 0.1),
        context="code",
        confidence=0.9,
        origin="synthetic",
        backend="paged_cpu",
        experimental=True,
        execution="conditional",
    )
    assert gate.decide(req).kept == (1,)
    for change, reason in [
        ({"confidence": 0.5}, "no_rule"),
        ({"context": "chat"}, "no_rule"),
        ({"context": "code+chat"}, "unknown"),
        ({"weights": (0.51, 0.49)}, "entropy"),
        ({"ids": (1,), "weights": (1.0,)}, "single"),
        ({"experimental": False, "execution": "full"}, "exact"),
    ]:
        assert gate.decide(req.model_copy(update=change)).reason == reason
    assert gate.elapsed_ns > 0 and gate.full_rate == pytest.approx(6 / 7)
    assert (
        Gate("r1", build(rule.model_copy(update={"min_gap": 0.95}))).decide(req).reason
        == "gap"
    )
    for text in ("Escreva uma função", "Write a function"):
        assert Encoder().encode(text).labels == ("code",)
    with pytest.raises(ValueError):
        Gate("r2", table)
    with pytest.raises(ValueError):
        build(rule, rule)
    with pytest.raises(ValueError):
        build(rule.model_copy(update={"support": 1}))
    with pytest.raises(ValueError):
        FrozenTable.restore(path, "other")
