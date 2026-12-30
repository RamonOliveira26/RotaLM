import pytest
from rotalm.policy.selection import (
    SelectionRequest,
    SelectionDecision,
    validate_backend,
)
from rotalm.config.schema import Settings
from rotalm.model.backend import Capabilities


def test_contract():
    config = Settings(policy="contextual")
    assert config.execution == "full"
    validate_backend(config, Capabilities(True))
    explicit = Settings(
        policy="contextual",
        mode="instrumented",
        execution="mass",
        experimental=True,
        tau=0.8,
    )
    with pytest.raises(ValueError):
        validate_backend(explicit, Capabilities(True, True, True))
    validate_backend(explicit, Capabilities(True, True, True, True))
    assert Settings.model_validate_json(explicit.canonical()) == explicit
    for patch in (
        dict(mode="simulation"),
        dict(policy="native", capacity=None),
        dict(device="cuda"),
        dict(experimental=False),
        dict(source="local_trace"),
    ):
        with pytest.raises(ValueError):
            Settings.model_validate({**explicit.model_dump(), **patch})
    legacy = Settings(policy="selection", experimental=True)
    assert legacy.policy == "lru" and legacy.execution == "mass"


def test_single():
    req = SelectionRequest(
        layer=0,
        position=0,
        phase="decode",
        ids=(1,),
        weights=(1.0,),
        backend="paged_cpu",
        origin="synthetic",
    )
    decision = SelectionDecision(
        request=req, kept=req.ids, weights=req.weights, retained=1.0, reason="single"
    )
    assert SelectionDecision.model_validate_json(decision.model_dump_json()) == decision
    for patch in (
        dict(tau=0.0),
        dict(k_min=2),
        dict(origin="replay"),
        dict(origin="unknown"),
        dict(backend="native"),
        dict(ids=()),
        dict(tau=float("nan")),
    ):
        with pytest.raises(ValueError):
            SelectionRequest.model_validate({**req.model_dump(), **patch})
    with pytest.raises(ValueError):
        SelectionDecision.model_validate({**decision.model_dump(), "kept": (2,)})
