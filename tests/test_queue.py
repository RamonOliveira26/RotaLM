from concurrent.futures import ThreadPoolExecutor
import pytest
from rotalm.worker.queue import Queue, Supervisor
from rotalm.storage.catalog import Catalog
from rotalm.core.errors import DomainError


def test_owners(tmp_path):
    a, b = Queue(Catalog(tmp_path)), Queue(Catalog(tmp_path))
    campaign = a.submit("campaign", {}, "1")
    run = a.submit("demo", {}, "1")
    assert b.submit("demo", {}, "1") == run
    with pytest.raises(DomainError):
        b.submit("demo", {"seed": 3}, "1")
    with ThreadPoolExecutor(2) as threads:
        owners = [job for job in threads.map(lambda q: q.claim(), (a, b)) if job]
    assert len(owners) == 1 and owners[0].run == run
    assert a.pulse(owners[0]) and b.recover(0) == 0
    a.db.transition(run, "running")
    a.db.transition(run, "finalizing")
    with pytest.raises(DomainError):
        a.finish(owners[0], "succeeded", "missing")
    with a.db.connect(True) as c:
        c.execute("UPDATE jobs SET start=-1")
    assert Queue(Catalog(tmp_path)).recover(0) == 1 and b.state(run) == "interrupted"
    assert not b.pulse(owners[0])
    with pytest.raises(DomainError):
        a.db.transition(run, "running")
    b.cancel(campaign)
    assert a.state(campaign) == "cancelled" and not a.claim()


def test_spawn(tmp_path):
    queue = Queue(Catalog(tmp_path), 1)
    run = queue.submit("demo", {}, "k")
    with pytest.raises(DomainError):
        queue.submit("demo", {}, "other")
    supervisor = Supervisor(queue)
    supervisor.start()
    supervisor.shutdown(120)
    assert not supervisor.thread.is_alive()
    assert queue.state(run) == "succeeded"
    with queue.db.connect() as c:
        row = c.execute("SELECT owner,result FROM jobs WHERE run=?", (run,)).fetchone()
    assert row[0] is None and queue.db.read(run, row[1])
    with pytest.raises(DomainError):
        queue.submit("demo", {}, "other")
