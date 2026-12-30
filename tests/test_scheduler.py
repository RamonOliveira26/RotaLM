from threading import Event
import pytest
from rotalm.core.errors import DomainError
from rotalm.runtime.pool import Key
from rotalm.runtime.scheduler import Scheduler

a, b, c, d = [Key("tiny", 0, i) for i in range(4)]


def test_promotion():
    started, release = Event(), Event()
    order = []

    def produce(job):
        order.append(job.key)
        if job.key == a:
            started.set()
            assert release.wait(15)

    s = Scheduler(produce, 2)
    try:
        first = s.submit(a)
        assert started.wait(15) and first.state == "copying"
        assert first is s.submit(a, mandatory=True) and first.promoted
        assert not s.cancel(first)
        with pytest.raises(TimeoutError):
            first.wait(0)
        other = s.submit(b)
        victim = s.submit(c)
        with pytest.raises(DomainError):
            s.submit(d)
        demand = s.submit(d, mandatory=True)
        assert victim.state == "cancelled" and victim.started is None
        release.set()
        other.wait()
        demand.wait()
        assert order == [a, d, b]
    finally:
        release.set()
        s.shutdown()
    s.shutdown()
    assert s.audit() == (0, 0, 0)
    with pytest.raises(DomainError):
        s.submit(c)


def test_order():
    started, release = Event(), Event()
    now = [10]

    def produce(job):
        if job.key == a:
            started.set()
            assert release.wait(15)
        if job.key == b:
            raise OSError("origem")

    s = Scheduler(produce, 1, workers=2, clock=lambda: now[0])
    try:
        assert s.submit(c, deadline=1).state == "expired"
        pending = s.submit(a, deadline=20)
        assert started.wait(15)
        second = s.submit(c)
        second.wait()
        assert not pending.done.is_set() and pending.reservation != second.reservation
        with pytest.raises(OSError):
            s.submit(b).wait()
        now[0] = 21
        release.set()
        pending.wait()
        assert pending.late and pending.completed == 21
    finally:
        release.set()
        s.shutdown()


def test_cancel():
    started = Event()

    def produce(job):
        started.set()
        assert job.cancelled.wait(15)

    s = Scheduler(produce, 1)
    first = s.submit(a)
    assert started.wait(15)
    queued = s.submit(b)
    s.shutdown()
    assert first.state == queued.state == "cancelled"
    new = Scheduler(lambda j: None, 1)
    try:
        job = new.submit(a)
        job.wait()
        assert job.version != first.version and not new.cancel(first)
    finally:
        new.shutdown()
