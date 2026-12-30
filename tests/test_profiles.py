import numpy as np
import pytest
from rotalm.config.schema import Settings
from rotalm.policy.profiles import Profiles
from rotalm.data.e1 import Sample
from rotalm.policy.eviction import lru_counts


def sample(i, task, ids):
    return Sample(i, task, 0, np.array(ids).reshape(-1, 1, 1), None)


def test_exclusion():
    data = [sample(1, "a", [2] * 6), sample(2, "a", [1, 1]), sample(3, "b", [0, 0])]
    profiles = Profiles(data, 3)
    assert profiles.fixed(1, 1, "global").rank.tolist() == [[0]]
    diagnosis = profiles.fixed(1, 1, "task_diagnostic")
    assert diagnosis.rank.tolist() == [[1]]
    assert diagnosis.loads == 7 and diagnosis.hits == 0
    with pytest.raises(ValueError, match="excluir"):
        profiles.fixed(3, 1, "task_diagnostic")
    with pytest.raises(ValueError):
        Settings(policy="oracle_analysis")
    for pid in (1, 2):
        oracle = profiles.fixed(pid, 1, "oracle_analysis")
        for kind in ["global", "task_diagnostic"]:
            assert oracle.hits >= profiles.fixed(pid, 1, kind).hits


def test_locality_beats_static():
    row = sample(1, "a", [0] * 4 + [1] * 4)
    fixed = Profiles([row], 2).fixed(1, 1, "oracle_analysis")
    assert sum(lru_counts(row.ids[:, 0, :].tolist(), 1)) > fixed.hits == 4
