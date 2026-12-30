import pytest
from rotalm.runtime.pool import Key
from rotalm.bench.transfers import Ledger, simulated
from rotalm.replay.engine import Budget, Replay


def test_ledger():
    ledger = Ledger(256)
    a = ledger.start(Key("r", 0, 0), 64, "file_host", 0, planned=True, search_ns=3)
    ledger.complete(a, 10)
    for t in (10, 12, 14):
        ledger.access(a, t, t)
    b = ledger.start(Key("r", 0, 1), 64, "host_device", 2, planned=True)
    ledger.complete(b, 12)
    ledger.access(b, 4, 12)
    ledger.retire(a, 18)
    c = ledger.start(Key("r", 0, 2), 64, "file_host", 20, planned=True)
    ledger.complete(c, 24)
    ledger.start(Key("r", 0, 3), 64, "file_host", 25, planned=True)
    d = ledger.start(Key("r", 0, 0), 64, "file_host", 25)
    ledger.complete(d, 28)
    ledger.access(d, 25, 28)
    result = ledger.finish(30)
    assert result["transferred_bytes"] == {"file_host": 192, "host_device": 64}
    assert result["precision"] == 2 / 3 and result["coverage"] == 4 / 5
    assert (
        result["hit"] == 3
        and result["wait"]
        == result["demand"]
        == result["unused"]
        == result["cancelled"]
        == 1
    )
    assert (
        result["accesses"] == 5
        and result["objects"] == 3
        and result["blocked_ns"] == 11
    )
    assert result["balance_bytes"] == 0 and len({e.id for e in ledger.events}) == len(
        ledger.events
    )
    with pytest.raises(ValueError):
        ledger.complete(d, 29)


def test_bounds():
    assert Ledger(1).finish(0)["coverage"] is None
    ledger = Ledger(1)
    a = ledger.start(Key("r", 0, 0), 1, "file_host", 0)
    with pytest.raises(ValueError):
        ledger.access(a, 1, 2)
    with pytest.raises(ValueError):
        ledger.start(Key("r", 0, 1), 1, "file_host", 1)
    row = Replay(Budget(1)).step(0, (0,))
    sim = simulated([row, row])
    assert sim["loads"] == 1 and sim["transferred_bytes"] is sim["blocked_ns"] is None
