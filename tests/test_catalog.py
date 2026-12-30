from concurrent.futures import ThreadPoolExecutor
import sqlite3
import pytest
from rotalm.core.errors import DomainError
from rotalm.storage.catalog import Catalog


def running(db):
    run = db.create()
    db.transition(run, "preparing")
    db.transition(run, "running")
    return run


def test_migrate_and_backup(tmp_path):
    db = Catalog(tmp_path / "state")
    run = running(db)
    key = db.publish(run, b"123")
    second = Catalog(db.root)
    assert second.read(run, key) == b"123"
    with db.connect() as c:
        assert c.execute("PRAGMA user_version").fetchone()[0] == 1
        with pytest.raises(sqlite3.IntegrityError):
            c.execute("INSERT INTO attempts VALUES ('missing',NULL)")
    db.backup(tmp_path / "copy")
    restored = Catalog(tmp_path / "copy")
    assert restored.manifest(run) == db.manifest(run)
    assert restored.read(run, key) == b"123"
    (db.root / run / key).write_bytes(b"321")
    with pytest.raises(DomainError, match="integridade"):
        db.read(run, key)
    with pytest.raises(DomainError, match="integridade"):
        db.read(run, "../catalog.sqlite")


def test_wal(tmp_path):
    db = Catalog(tmp_path)
    run = running(db)
    key = db.publish(run, b"1")
    with db.connect(True) as writer, ThreadPoolExecutor(2) as pool:
        writer.execute("UPDATE runs SET state='finalizing' WHERE id=?", (run,))
        jobs = [pool.submit(db.read, run, key) for _ in range(2)]
        assert [job.result(timeout=4) for job in jobs] == [b"1", b"1"]


def test_cancel_quota_and_recovery(tmp_path):
    db = Catalog(tmp_path, quota=2)
    run = running(db)
    with pytest.raises(DomainError, match="cancelada"):
        db.publish(run, b"x", cancelled=lambda: True)
    assert not db.manifest(run) and not list((tmp_path / run).iterdir())
    db.publish(run, b"12")
    with pytest.raises(DomainError, match="indisponível"):
        db.publish(run, b"3")
    for suffix in [".part", ""]:
        (tmp_path / run / ("0" * 32 + suffix)).write_bytes(b"orphan")
    assert db.recover() == 2 and db.recover() == 0
    assert len(db.manifest(run)) == 1
    db.transition(run, "cancel_requested", "user")
    db.transition(run, "cancelled")
    with pytest.raises(DomainError):
        db.transition(run, "succeeded")
    with pytest.raises(DomainError):
        db.publish(run, b"")
    assert db.create(run) != run
