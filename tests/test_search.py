from dataclasses import replace
import pytest
from rotalm.data.splits import Item, Split
from rotalm.policy.search_exact import Corpus, Pair, build, Exact


def test_exact():
    entries = tuple(
        (Item(i, i, "v", "pt", "code", "control", i), part)
        for i, part in [("a", "calibration"), ("b", "calibration"), ("t", "test")]
    )
    split = Split(entries, 42, ())
    meta = Corpus("tiny", "v1", 3, 4, 0, "decode", 1, split.digest, 42)
    x = ((0, 1.0),)
    y = ((1, 1.0),)
    p = Pair("a", 0, 1, x, (0, 2))
    records = build(
        meta,
        split,
        [p, p, replace(p, sample="b", observed=(1, 2)), replace(p, vector=y)],
    )
    assert len(records) == 2
    index = Exact(meta, records)
    result = index.query(x, meta, 8)
    assert result.probabilities == (0.5, 0.5, 1.0, 0.0)
    assert result.bytes_index > 0 and result.duration_ns >= 0
    assert not index.query((), meta, 2).neighbors
    assert not index.query(((2, 1.0),), meta, 2).neighbors
    assert not index.query(x + y, meta, 2, 0.8).neighbors
    tie = index.query(x + y, meta, 10)
    assert [i for i, _ in tie.neighbors] == sorted(r.id for r in records)
    assert tie.neighbors[0][1] == pytest.approx(2**-0.5)
    for change in [dict(model="other"), dict(dimension=4), dict(split_hash="other")]:
        with pytest.raises(ValueError):
            index.query(x, replace(meta, **change), 1)
    for bad in [replace(p, sample="t"), replace(p, target=3)]:
        with pytest.raises(ValueError):
            build(meta, split, [bad])
