from random import Random
import pytest
from rotalm.policy.eviction import lru_counts
from rotalm.replay.engine import Replay, Budget
from rotalm.config.schema import Settings


def naive(groups, b):
    order = []
    for group in groups:
        hits = len(set(group) & set(order))
        order = [i for i in order if i not in group] + list(group)
        order = order[-b:]
        yield hits, tuple(order)


def test_equivalence():
    rng = Random(71)
    groups = [tuple(rng.sample(range(7), rng.randint(1, 4))) for _ in range(80)]
    groups.extend([groups[-1], (0, 1), (2, 3), (0, 1)])
    for b in range(1, 9):
        control = list(naive(groups, b))
        assert lru_counts(groups, b) == tuple(s[0] for s in control)
        engine = Replay(Budget(b))
        for group, (hits, after) in zip(groups, control, strict=True):
            event = engine.step(0, group)
            assert (len(event.hits), event.after) == (hits, after)
            assert event.used_slots <= b


def test_variants():
    def run(policy):
        engine = Replay(Budget(2), policy=Settings(policy=policy).policy)
        return [engine.step(0, g) for g in [(1,), (2,), (1,), (3,), (2,)]]

    assert run("lfu")[3].evicted == (2,)
    assert run("fifo")[3].evicted == (1,)
    assert run("random") == run("random")
    assert sum(len(s.hits) for s in run("none")) == 0
    lfu = Replay(Budget(2), policy="lfu")
    lfu.step(0, (2, 1))
    assert lfu.step(0, (3,)).evicted == (2,)


def test_pending_and_pins():
    engine = Replay(Budget(1))
    assert engine.reserve(0, 1)
    event = engine.step(0, (1,))
    assert event.waiting == (1,) and not event.loads and not event.hits
    engine.layers[0].protected.add(1)
    with pytest.raises(ValueError):
        engine.step(0, (2,))
    assert engine.step(0, (1,)).hits == (1,)
