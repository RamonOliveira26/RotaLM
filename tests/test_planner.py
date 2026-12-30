from pathlib import Path
from random import Random
import pytest
from rotalm.policy.predict import Forecast
from rotalm.policy.planner import Planner, Cost, table


def test_plan():
    costs = table(Path("examples/costs-synthetic.json"), "synthetic")
    f = Forecast(0, "decode", 1, 4, (0.8, 0.8), (), 0)
    planner = Planner(1, 250, 1)
    plan = planner.plan(f, costs, available=300, deadline_ms=10)
    assert plan.copies[0].expert == 1 and plan.benefit_ms == pytest.approx(1.4)
    assert (
        planner.plan(f, costs, available=300, deadline_ms=10, fixed_ms=2).reason
        == "fixed_cost"
    )
    assert not planner.plan(f, costs, available=300, deadline_ms=1).copies
    assert not planner.plan(
        f,
        costs,
        available=300,
        deadline_ms=10,
        resident=frozenset([0]),
        protected=frozenset([1]),
    ).copies
    planner.feedback(4, 4)
    assert [
        planner.plan(f, costs, available=300, deadline_ms=10).reason for _ in range(3)
    ] == ["cooldown", "cooldown", "positive"]
    with pytest.raises(ValueError):
        table(Path("examples/costs-synthetic.json"), "cpu")


def test_properties():
    rng = Random(7)
    for seq in range(150):
        f = Forecast(0, "decode", 1, seq, tuple(rng.random() for _ in range(8)), (), 0)
        costs = {
            i: Cost(rng.randint(1, 10), 1, 1, 0, eviction_ms=float(i == 3))
            for i in range(8)
        }
        available = rng.randrange(25)
        p = Planner(3, 17, 3)
        args = dict(
            available=available, deadline_ms=1, pending=frozenset([0]), used_traffic=2
        )
        plan = p.plan(f, costs, **args)
        assert p.plan(f, costs, **args).copies == plan.copies
        assert sum(c.size for c in plan.copies) <= min(15, available)
        assert len(plan.copies) <= 2 and all(
            c.expert not in (0, 3) for c in plan.copies
        )
