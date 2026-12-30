from dataclasses import replace
import json
import subprocess
import sys
import pytest
from rotalm.cli.doctor import Inventory, estimate, report, granite, energy_available


def test_inventory():
    inv = Inventory("controle", "cpu", 2, 12, 10**10, "test", True)
    data = report(inv)
    assert not data["cpu_candidate"] and not data["cuda_candidate"]
    assert any("driver" in s for s in data["actions"])
    inv = replace(inv, ram_free=granite()["total"], cuda_free=10)
    assert report(inv)["cpu_candidate"] and not report(inv)["cuda_candidate"]
    assert any("VRAM" in s for s in report(inv)["actions"])
    assert report(replace(inv, cuda_free=inv.ram_free))["cuda_candidate"]


def test_sensor(tmp_path, monkeypatch):
    folder = tmp_path / "package"
    folder.mkdir()
    (folder / "energy_uj").write_text("0")
    assert energy_available(tmp_path)

    def denied(*a, **kw):
        raise PermissionError()

    monkeypatch.setattr(type(folder), "read_text", denied)
    assert not energy_available(tmp_path)


def test_kv():
    args = dict(
        fixed=10,
        experts=20,
        layers=2,
        batch=1,
        length=3,
        kv_heads=2,
        head_dim=4,
        width=4,
        activations=2,
        reserve=1,
    )
    assert estimate(**args)["kv"] == 384
    assert estimate(**args)["total"] == 417
    args["width"] = 0
    with pytest.raises(ValueError):
        estimate(**args)
    assert granite()["kv"] == 50331648


def test_cli():
    cmd = [sys.executable, "-m", "rotalm", "doctor"]
    raw = subprocess.check_output(cmd + ["--json"])
    assert json.loads(raw)["observed"]["ram_free"] >= 0
    assert b"estimated_granite_fp32_bytes" in subprocess.check_output(cmd)
