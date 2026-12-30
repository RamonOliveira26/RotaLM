from concurrent.futures import ThreadPoolExecutor
from threading import Barrier, Event
import pytest
from rotalm.core.errors import DomainError
from rotalm.runtime.pool import Pool, Key

a, b, c = Key("v", 0, 0), Key("v", 0, 1), Key("v", 1, 0)


def fill(dest, stage):
    dest[:] = bytes([3]) * len(dest)


def test_memory():
    pool = Pool(384, 1, layers=2)
    with pool.acquire(a, 3, fill, staging=65) as data:
        assert bytes(data) == bytes([3]) * 3
        assert pool.state(a) == "in_use" and pool.peak == 192
        with pytest.raises(DomainError), pool.acquire(b, 3, fill):
            pytest.fail()
        with pool.acquire(c, 64, fill):
            assert pool.usage() == 128
        with pytest.raises(DomainError):
            pool.discard(a)
    assert pool.state(a) == "releasable"
    with pytest.raises(ValueError):
        bytes(data)
    with pool.acquire(b, 64, fill):
        assert pool.state(a) == "absent"
    assert pool.peak <= 384


def test_contention():
    pool = Pool(128, 1)
    barrier = Barrier(2, timeout=10)
    started = Event()
    release = Event()

    def copy(dest, stage):
        started.set()
        assert release.wait(10)
        fill(dest, stage)

    def worker():
        with pool.acquire(a, 32, copy, staging=40) as buf:
            barrier.wait()
            count = pool.entries[a].consumers
            barrier.wait()
            return count, buf[0]

    with ThreadPoolExecutor(2) as workers:
        first = workers.submit(worker)
        assert started.wait(10)
        assert pool.state(a) == "copying" and pool.usage() == 128
        second = workers.submit(worker)
        release.set()
        assert first.result() == second.result() == (2, 3)
    assert pool.copies == 1 and pool.usage() == 64
    assert pool.entries[a].consumers == 0


def test_errors():
    pool = Pool(128, 2)
    cancelled = Event()

    def abort(data, stage):
        cancelled.set()

    with (
        pytest.raises(DomainError, match="cancelada"),
        pool.acquire(a, 2, abort, temporary=1, cancelled=cancelled.is_set),
    ):
        pytest.fail()

    def bad(data, stage):
        raise OSError()

    with pytest.raises(OSError), pool.acquire(a, 2, bad, staging=64):
        pytest.fail()
    assert not pool.entries and pool.usage() == 0 and pool.peak == 128
