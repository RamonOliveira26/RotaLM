import numpy as np
import pytest
from rotalm.data.e1 import Sample
from rotalm.policy.profiles import Fixed
from rotalm.policy.eviction import lru_counts
from rotalm.replay.warmup import windows


def test_warm():
    sample = Sample(0, "a", 5, np.array([[[0]], [[1]], [[2]]]), None)
    fixed = Fixed("task_diagnostic", np.array([[0, 3]]), 0, 3, 2)
    cold = windows(sample, 2, lengths=(1, 32))
    assert cold == windows(sample, 2, fixed, 0, (1, 32))
    assert cold[-1].hits == sum(lru_counts(sample.ids[:, 0].tolist(), 2))
    one, full = windows(sample, 2, fixed, 2, (1, 32))
    assert full.observed == 3 and full.hits == 1 and full.unused == 1
    assert one.hits > cold[0].hits and one.loads > cold[0].loads
    with pytest.raises(ValueError):
        windows(sample, 1, fixed, 2)


def test_order_and_waste():
    profile = Fixed("task_diagnostic", np.array([[0, 1]]), 0, 2, 2)
    sample = Sample(1, "a", 0, np.array([[[3]], [[0]]]), None)
    assert windows(sample, 2, profile, 2)[0].hits == 1
    sample.ids[1] = 1
    assert windows(sample, 2, profile, 2)[0].unused == 2


@pytest.mark.parametrize("p", [0, 4, 8, 16, 32])
def test_budget(p):
    sample = Sample(1, "a", 0, np.zeros((1, 40, 1), dtype=int), None)
    profile = Fixed("task_diagnostic", np.tile(np.arange(32), (40, 1)), 0, 40, 1280)
    row = windows(sample, 32, profile, p)[0]
    assert row.initial == p * 40
    assert row.loads == row.initial + row.misses
