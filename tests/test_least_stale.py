import pytest
from rotalm.policy.least_stale import simulate, compare_groups, EXAMPLE
from rotalm.storage.catalog import Catalog
from rotalm.core.resources import Resources


def test_hand(tmp_path):
    rows = compare_groups(EXAMPLE, [2, 3])
    assert [r["hits"] for r in rows] == [0, 0, 0, 1]
    assert rows[3]["resident"] == [(0, 2), (1, 0), (1, 1)]
    assert Resources(Catalog(tmp_path)).require(
        "policies", "least-stale-adapted"
    ).compatible == ["global-replay"]
    assert (
        simulate([(0, 0, (0, 1)), (1, 0, (1, 0))], 2, "least-stale-adapted")["hits"]
        == 2
    )


def test_limits():
    for groups, b in [(EXAMPLE, 0), (EXAMPLE[::-1], 3), ([], 2), ([(0, 0, (1, 1))], 2)]:
        with pytest.raises(ValueError):
            simulate(groups, b, "least-stale-adapted")
