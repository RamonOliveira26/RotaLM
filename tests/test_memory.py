from importlib.util import find_spec
from types import SimpleNamespace as NS
import pytest
from rotalm.bench.memory import Sampler, snapshot, run
from rotalm.core.errors import DomainError


def test_guard():
    s = Sampler(1024)
    s.sample()
    with pytest.raises(MemoryError):
        s.check()
    pool = NS(entries={1: NS(buffer=bytearray(800))}, usage=lambda: 100, limit=100)
    with pytest.raises(DomainError):
        snapshot(NS(model=None, pool=pool))


@pytest.mark.slow
@pytest.mark.skipif(find_spec("torch") is None, reason="perfil CPU")
def test_trials():
    rows = run(fault=True)
    print(rows)
    assert len({row["pid"] for row in rows}) == 4
    assert rows[-1]["status"] == "allocation_failed" and rows[-1]["released"]
    for row in rows[:3]:
        assert row["status"] == "pass" and row["tokens"] == 2 and row["released"]
        assert row["peak_rss"] >= row["capacity"] and row["sample_ns"] > 0
        assert row["steps"]["decode"]["experts"] == row["capacity"]
        assert row["steps"]["decode"]["kv"] > row["steps"]["prefill"]["kv"] > 0
        assert row["steps"]["close"]["experts"] == 0
        assert row["steps"]["close"]["read_bytes"] >= row["capacity"]
    assert rows[0]["capacity"] == 4608


@pytest.mark.model
@pytest.mark.slow
def test_real():
    rows = run(False, limit=8 * 1024**3)
    print(rows)
    if all(r["status"] == "blocked_external" for r in rows):
        pytest.skip("RAM paginada insuficiente")
    assert any(r["status"] == "pass" for r in rows)
    assert all(r["status"] in ("pass", "blocked_external") for r in rows)
