import json
from pathlib import Path
import sys
import subprocess
import pytest
from rotalm.bench.protocol import read
from rotalm.cli import main
from rotalm.config.schema import Settings
from rotalm.core.errors import DomainError
from rotalm.core.identity import Clock
from rotalm.core.services import Services, Local
from rotalm.storage.catalog import Catalog


def test_standalone():
    subprocess.run(
        [
            sys.executable,
            "-c",
            "import sys,socket; socket.socket.connect=lambda *a: sys.exit(4);import rotalm.core.services; assert not any(m in sys.modules for m in ('torch','transformers','rotalm.cli','rotalm.api','fastapi'))",
        ],
        check=True,
        timeout=180,
    )


def test_services(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("ROTALM_STATE", str(tmp_path))
    calls = []
    db = Catalog(tmp_path)
    service = Services(db, Local(True), emit=calls.append, clock=Clock(tick=lambda: 5))
    assert main(["replay", "--config", "examples/replay-mini.json", "--json"]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report == service.inspect(report["run_id"])
    assert service.simulate(Settings())["hits"] == report["hits"]
    assert main(["bench", "plan", "--config", "examples/pareado.json"]) == 0
    assert json.loads(capsys.readouterr().out) == service.plan(
        read(Path("examples/pareado.json"))
    )
    assert calls and all(e.time_ns == 5 and e.schema_version == 1 for e in calls)
    with pytest.raises(DomainError):
        Services(db, Local(False)).resources()
