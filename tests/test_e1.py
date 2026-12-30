import pytest
import numpy as np
from rotalm.data.e1 import load, parse, Profile, audit


def table():
    import pyarrow as pa

    rows = [
        (
            p,
            "a" if p == 0 else "b",
            p * 3 + step,
            layer,
            [3, 1],
            [np.float16(0.625), np.float16(0.375)],
        )
        for p in range(2)
        for step in range(3)
        for layer in range(2)
    ]
    return pa.Table.from_arrays(
        [
            pa.array(data, type=kind)
            for data, kind in zip(
                zip(*rows[::-1]),
                [
                    pa.int32(),
                    pa.string(),
                    pa.int32(),
                    pa.int16(),
                    pa.list_(pa.int16(), 2),
                    pa.list_(pa.float16(), 2),
                ],
                strict=True,
            )
        ],
        names=["prompt_id", "task", "token_pos", "layer", "experts", "weights"],
    )


def test_small(tmp_path):
    import pyarrow as pa
    import pyarrow.parquet as pq

    data = table()
    profile = Profile(2, 2, 3, 2, 4, 2)
    a, b = parse(data, profile)
    assert a.first == 1 and b.first == 4 and b.ids.shape == (2, 2, 2)
    assert b.ids[0, 0].tolist() == [3, 1]
    assert list(b.rows())[-1]["token_pos"] == 5
    with pytest.raises(ValueError):
        parse(data.slice(1), profile)
    with pytest.raises(ValueError):
        parse(
            data.set_column(1, "task", pa.array(["a"] + ["b"] * 5 + ["a"] * 6)), profile
        )
    with pytest.raises(ValueError):
        parse(data.set_column(3, "layer", pa.array([0] * 12, type=pa.int16())), profile)
    path = tmp_path / "mini.parquet"
    pq.write_table(data, path)
    with pytest.raises(ValueError, match="divergente"):
        load(path)


@pytest.mark.slow
def test_e1():
    from rotalm.data.e1 import default_file

    if not default_file().exists():
        pytest.skip("prepare E1 com python -m rotalm.data.e1 --prepare")
    samples = load()
    report = audit()
    assert report["demands"] == 6062080
    assert len(samples) == 74 and len(set(s.task for s in samples)) == 10
    assert all(s.ids.shape == (256, 40, 8) for s in samples)
