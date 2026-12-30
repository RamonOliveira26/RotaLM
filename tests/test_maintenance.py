import runpy
import sqlite3
from time import monotonic
import json
import pytest
from rotalm.storage.catalog import Catalog
from rotalm.worker.queue import Queue, work
from rotalm.reports.bundle import make, verify

m = runpy.run_path("scripts/maintenance/manage.py")


def test_wal(tmp_path, monkeypatch):
    root = tmp_path / "data"
    monkeypatch.setenv("ROTALM_STATE", str(root))
    db = Catalog(root)
    q = Queue(db)
    backup = tmp_path / "copy"
    run = q.submit("demo", {}, "one")
    with pytest.raises(ValueError):
        m["snapshot"](db, backup, "a")
    with db.connect() as c:
        assert c.execute("pragma journal_mode").fetchone()[0] == "wal"
        work(root, "cpu")
        (root / "config.json").write_text('{"policy":"selection","experimental":true}')
        before = make(db, run)
        m["snapshot"](db, backup, "a")
        start = monotonic()
        new = tmp_path / "fresh"
        assert m["restore"](backup, new) == "a"
        print("restored s", monotonic() - start)
        assert json.loads((new / "config.json").read_bytes())["execution"] == "mass"
        assert verify(before) and make(Catalog(new), run) == before
        (backup / "config.json").write_text("{}")
        with pytest.raises(ValueError):
            m["restore"](backup, tmp_path / "bad")
        assert make(db, run) == before


def test_transaction(tmp_path, monkeypatch):
    root = tmp_path / "data"
    Catalog(root)
    pointer = tmp_path / "current"
    pointer.write_text("v1")
    with m["exclusive"](tmp_path), pytest.raises(sqlite3.OperationalError):
        m["maintain"](tmp_path, "backup", tmp_path / "busy", None)
    (root / "config.json").write_text('{"schema_version":99}')
    with pytest.raises(ValueError):
        m["maintain"](tmp_path, "activate", tmp_path / "bad", "v2")
    assert pointer.read_text() == "v1"
    (root / "config.json").write_text("{}")
    with pytest.raises(ValueError):
        m["maintain"](tmp_path, "activate", tmp_path / "missing", "v2")
    assert pointer.read_text() == "v1"
    monkeypatch.setitem(m["maintain"].__globals__, "smoke", lambda folder, state: None)
    m["maintain"](tmp_path, "activate", tmp_path / "copy", "v2")
    assert pointer.read_text().splitlines()[0] == "v2"
    m["maintain"](tmp_path, "rollback", tmp_path / "copy", None)
    assert pointer.read_text().splitlines()[0] == "v1"
    with pytest.raises(ValueError):
        m["maintain"](tmp_path, "uninstall", tmp_path / "unused", "v1")
