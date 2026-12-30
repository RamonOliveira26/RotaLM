from pathlib import Path
import pytest
from rotalm.data.traces import raw
from rotalm.replay.engine import Replay, Budget


def manual():
    return list(raw(Path("examples/public/manual.jsonl")))


def test_manual():
    data = manual()
    steps = list(Replay(Budget(2)).run(data))
    assert [len(s.hits) for s in steps] == [0, 1, 2, 0]
    assert [len(s.misses) for s in steps] == [2, 1, 0, 2]
    assert [s.after for s in steps] == [(0, 1), (1, 2), (2, 1), (3, 0)]
    assert len({load.event_id for s in steps for load in s.loads}) == 5
    assert all(len(s.hits) + len(s.misses) == len(s.requested) for s in steps)
    assert sum(len(s.hits) for s in Replay(Budget(4)).run(data)) == 4
    stale = set(steps[1].prefix.ready)
    assert len(stale.intersection(steps[2].requested)) == 1


def test_causal():
    def run(last):
        rows = manual()
        rows[-1]["experts"] = last
        return list(
            Replay(Budget(2), predict=lambda p: p.history[-1] if p.history else ()).run(
                rows
            )
        )

    a, b = run([0, 2]), run([3, 1])
    assert a[:-1] == b[:-1] and a[-1].prediction == b[-1].prediction
    engine = Replay(Budget(2))
    assert not engine.step(0, (1,)).hits
    assert not engine.step(1, (1,)).hits
    assert engine.step(0, (1,)).hits == (1,)
    rows = manual()[:1] * 2
    rows[1] = dict(rows[1], request_id="new")
    assert not any(s.hits for s in engine.run(rows))


def test_bytes():
    def size(layer, i):
        return i + 1

    engine = Replay(Budget(size_bytes=3, bypass=True), size=size)
    assert engine.step(0, (0, 1)).used_bytes == 3
    assert engine.step(0, (2,)).evicted == (0, 1)
    assert engine.step(0, (3,)).loads[0].reason == "bypass"
    with pytest.raises(ValueError):
        Replay(Budget(size_bytes=1), size=size).step(0, (1,))
    assert engine.reserve(1, 1)
    assert not engine.reserve(1, 2)
    engine.complete(1, 1)
    assert engine.step(1, (1,)).hits == (1,)
