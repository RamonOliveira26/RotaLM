from dataclasses import FrozenInstanceError
import pytest
from rotalm.policy.history import History


def test_prefix():
    h = History(2, 4, 0.5)
    assert h.snapshot(0).position == -1
    events = [(0, (1, 2)), (1, (1, 3)), (3, (2, 3))]
    for t, (pos, group) in enumerate(events):
        before = h.snapshot(0)
        cut = h.observe("decode", pos, 0, group)
        expected = {
            i: sum(0.5 ** (pos - p) for p, g in events[: t + 1] if i in g)
            for i in {1, 2, 3}
        }
        assert dict(cut.frequencies) == {i: v for i, v in expected.items() if v}
        assert before.seq < cut.seq
    assert h.successors(0, (1, 3)) == (0, {})
    assert h.successors(0, (1, 2)) == (1, {1: 1, 3: 1})
    assert dict(cut.last)[1] == 1
    with pytest.raises(FrozenInstanceError):
        cut.seq = 8
    with pytest.raises(ValueError):
        h.observe("decode", 1, 0, (0,))
    h.reset()
    assert h.snapshot(0).group == () and not h.transitions


def test_adjacent():
    h = History(2, 4, 0.5, limit=2)
    first = h.observe("prefill", 0, 0, (1,))
    h.observe("prefill", 0, 1, (3,))
    assert h.successors(1, (1,), "layer") == (1, {3: 1})
    now = h.observe("decode", 1, 0, (0,), change="task_change")
    assert dict(now.frequencies)[1] == 0.05 and now.change == "task_change"
    assert first.vector(4) == {5: 1}
    assert not h.transitions
    for n in range(2, 20):
        h.observe("decode", n, 0, (n % 4,))
    assert len(h.groups) <= 4 and len(h.transitions) == 2
