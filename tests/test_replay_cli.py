import json
from pathlib import Path
import sys
import subprocess
import pytest
from rotalm.cli import main
from rotalm.storage.catalog import Catalog


def test_clean(tmp_path, monkeypatch):
    monkeypatch.setenv("ROTALM_STATE", str(tmp_path))

    def call(*args):
        return json.loads(
            subprocess.check_output(
                [sys.executable, "-m", "rotalm", *args, "--json"],
                cwd=tmp_path,
                timeout=240,
            )
        )

    result = call("demo", "--offline")
    assert result == call("inspect", result["run_id"])
    assert result["steps"][-1]["after"] == [3, 0]
    replay = call(
        "replay", "--config", str(Path("examples/replay-mini.json").resolve())
    )
    assert (replay["hits"], replay["loads"]) == (3, 5)
    imported = call(
        "import-trace",
        str(Path("examples/public/manual.jsonl").resolve()),
        "--layers",
        "1",
        "--experts",
        "4",
    )
    assert imported["routes"] == 4 and imported["demands"] == 8


def test_interrupt(tmp_path, monkeypatch):
    from rotalm.cli import replay

    monkeypatch.setenv("ROTALM_STATE", str(tmp_path))

    def interrupt(*a, **kw):
        raise KeyboardInterrupt()

    monkeypatch.setattr(replay, "ordered", interrupt)
    assert main(["import-trace", "unused", "--layers", "1", "--experts", "4"]) == 130
    with Catalog(tmp_path).connect() as db:
        assert [row[0] for row in db.execute("SELECT state FROM runs")] == ["cancelled"]


@pytest.mark.slow
def test_full(tmp_path, monkeypatch, capsys):
    from rotalm.data import e1

    path = e1.default_file()
    if not path.exists():
        pytest.skip("E1 ausente. Execute python -m rotalm.data.e1 --prepare")
    monkeypatch.setattr(e1, "default_file", lambda: path)
    monkeypatch.setenv("ROTALM_STATE", str(tmp_path))
    assert (
        main(["replay", "--config", "examples/replay-e1.json", "--check", "--json"])
        == 0
    )
    result = json.loads(capsys.readouterr().out)
    assert result["verified"]
    db = Catalog(tmp_path)
    stats = {}
    for key in result["files"].values():
        report = json.loads(db.read(result["run_id"], key))
        assert report["windows"]["32"][-1]["loads"] == report["counts"]["warm_loads"]
        for field, value in report["counts"].items():
            stats[field] = stats.get(field, 0) + value
    assert stats == result["counts"]
    for field, value in stats.items():
        assert sum(r[field] for r in result["by_task"].values()) == value
