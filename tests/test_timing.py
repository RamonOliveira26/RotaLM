from rotalm.bench.timing import Timing
import pytest


def test_emissions():
    t = Timing()
    t.mark("sent", domain="client", time_ns=1)
    t.mark("accepted", time_ns=0)
    t.mark("prefill_start", domain="engine", time_ns=2)
    t.mark("generated", domain="engine", token=0, time_ns=9)
    for i, value in enumerate([100, 140, 190]):
        t.mark("emitted", token=i, time_ns=value * 10**6)
    t.mark("visible", domain="client", time_ns=15)
    t.mark("finished", time_ns=200_000_000)
    r = t.metrics()
    assert (
        r["ttft_ns"] == 100_000_000
        and r["tpot_ns"] == 45_000_000
        and r["total_ns"] == 200_000_000
    )
    assert (
        r["decode_tokens_s"] == pytest.approx(2 / 0.09)
        and r["visible_ns"] == 14
        and r["engine_ttft_ns"] == 7
    )
    with pytest.raises(ValueError):
        t.mark("finished", time_ns=0)


@pytest.mark.parametrize("n", [0, 1, 2])
def test_small(n):
    ticks = iter(range(10))
    t = Timing(lambda: next(ticks))
    t.mark("accepted")
    with t.region("queue"):
        pass
    with t.region("copy"), t.region("decision"):
        pass
    for i in range(n):
        t.mark("emitted", token=i, time_ns=7)
    if not n:
        t.mark("cancelled")
    t.mark("finished", time_ns=9)
    r = t.metrics()
    assert r["regions_ns"]["queue"] == 1 and r["overlap_ns"] == 1
    assert r["ttft_ns"] == (7 if n else None) and r["tpot_ns"] == (
        0 if n == 2 else None
    )
    assert r["decode_tokens_s"] is None and r["cancelled"] == (n == 0)
