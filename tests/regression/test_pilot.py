import numpy as np
import pytest
from rotalm.data.e1 import Sample, load, default_file
from rotalm.replay.pilot import compare, first_difference


def test_permutation():
    def sample(i, ids):
        return Sample(i, "a", 12, np.asarray(ids).reshape(3, 1, 2), None)

    a = sample(1, [0, 1, 1, 2, 1, 0])
    b = sample(2, [3, 2, 2, 1, 0, 3])
    changed = sample(1, [0, 1, 2, 1, 1, 0])
    assert first_difference(a, a) is None
    assert first_difference(a, changed) == (1, 13, 0, 0, 1, 2)
    assert (
        compare([a, b], 1, 4)["cold_hits"] != compare([changed, b], 1, 4)["cold_hits"]
    )


@pytest.mark.slow
@pytest.mark.parametrize(
    "b,expected",
    [
        (16, (22.302378, 28.006559, 49.248410)),
        (32, (36.064206, 42.619134, 62.901446)),
        (64, (56.003797, 62.160034, 78.100833)),
    ],
)
def test_historical(b, expected):
    if not default_file().exists():
        pytest.skip("E1 ausente. Rode python -m rotalm.data.e1 --prepare")
    result = compare(load(), b)
    print(b, result)
    total = result["demands"]
    assert total == 6062080
    counts = tuple(result[k] for k in ("global_hits", "task_hits", "cold_hits"))
    if b == 32:
        assert counts == (2186241, 2583606, 3813136)
        assert total - counts[2] == 2248944
        assert result["warm_loads"] == 2317220
    assert tuple(round(100 * x / total, 6) for x in counts) == expected
