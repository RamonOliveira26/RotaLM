import json
import pytest
from rotalm.core.errors import DomainError
from rotalm.storage.catalog import Catalog
from rotalm.storage.inventory import inventory, discard
from rotalm.cli import main


def test_dispose(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("ROTALM_STATE", str(tmp_path))
    db = Catalog(tmp_path)
    run = db.create()
    db.transition(run, "preparing")
    db.transition(run, "running")
    key = db.publish(run, b"routes")
    report = db.publish(
        run,
        json.dumps(
            dict(
                run_id=run,
                status="succeeded",
                profile="granite-cpu",
                text="private-123",
                name="private-123",
            )
        ).encode(),
    )

    def act(action):
        return discard(db, run, key, action, action + " " + key)

    with pytest.raises(DomainError):
        act("trash")
    db.transition(run, "finalizing")
    db.transition(run, "succeeded")
    assert inventory(db)[0]["block"] == "Entrada privada ausente"
    assert main(["inventory"]) == 0 and "private-123" not in capsys.readouterr().out
    assert main(["discard", run, key]) == 0 and report in capsys.readouterr().out
    with pytest.raises(DomainError):
        discard(db, run, "../catalog.sqlite")
    with pytest.raises(DomainError):
        discard(db, run, key, "trash", "")
    act("trash")
    assert len(db.manifest(run)) == 1
    with pytest.raises(DomainError):
        db.read(run, key)
    act("restore")
    assert db.read(run, key) == b"routes"
    with pytest.raises(DomainError):
        act("purge")
    act("trash")
    act("purge")
    assert not (tmp_path / run / key).exists() and db.read(run, report)
    assert len(inventory(db)[0]["files"]) == 1
    with db.connect() as con:
        assert [
            r[0] for r in con.execute("SELECT action FROM disposal_log ORDER BY rowid")
        ] == ["trash", "restore", "trash", "purge"]
