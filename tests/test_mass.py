import pytest
from rotalm.policy.mass import select, distribution
from rotalm.policy.selection import SelectionRequest
from rotalm.core.errors import DomainError


def decide(weights, tau=0.8, minimum=1):
    return select(
        SelectionRequest(
            layer=2,
            position=5,
            phase="decode",
            origin="synthetic",
            backend="paged_cpu",
            ids=tuple(range(len(weights))),
            weights=weights,
            execution="mass",
            experimental=True,
            tau=tau,
            k_min=minimum,
        )
    )


def test_mass():
    a = decide((0.6, 0.25, 0.1, 0.05))
    assert a.kept == (0, 1) and a.retained == 0.85
    assert a.weights == pytest.approx((0.6 / 0.85, 0.25 / 0.85))
    b = decide((0.2, 0.5, 0.1, 1.2), 0.85)
    assert b.kept == (1, 3) and sum(b.weights) == pytest.approx(2.0)
    assert decide((0.5, 0.25, 0.25), 0.75).reason == "tie"
    assert decide((0.5, 0.5), 0.5).reason == "tie"
    assert decide((0.75, 0.25), 0.75).kept == (0,)
    assert decide((0.0, 0.0)).reason == "zero"
    assert decide((1.0, 0.0), minimum=2).reason == "all_required"
    exact = decide((0.6, 0.4), 1.0)
    assert exact.weights is exact.request.weights and exact.kept is exact.request.ids
    assert distribution([a, b, exact])[2]["executed"] == {2: 3}


def test_origin():
    with pytest.raises(DomainError):
        decide((-0.1, 1.1))
    with pytest.raises(ValueError):
        decide((float("inf"), 0.1))
