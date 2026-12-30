from datetime import datetime, timedelta, timezone, UTC
import json
from pathlib import Path
import subprocess
import sys
import pytest
from rotalm.core.identity import Clock, derive, fingerprint, new_id, quantity, revision
from rotalm.core.errors import DomainError


def test_identity():
    value = fingerprint({"a": 1.0, "b": quantity(1, "MiB")})
    code = "from rotalm.core.identity import fingerprint; print(fingerprint({'b':{'bytes':1048576},'a':1}))"
    assert (
        subprocess.check_output([sys.executable, "-c", code], text=True).strip()
        == value
    )
    assert fingerprint({"b": quantity(1, "MiB"), "a": 2}) != value
    assert derive(1, "23") != derive(12, "3")
    assert len({new_id() for _ in range(100)}) == 100
    assert quantity(1, "s") == quantity(1000, "ms")
    assert revision(Path.cwd(), {"a": "v1"})["data"] == {"a": "v1"}
    for invalid in [float("inf"), {1: 2, "1": 3}]:
        with pytest.raises(ValueError):
            fingerprint(invalid)


def test_zones():
    instant = datetime(2026, 1, 1, tzinfo=UTC)
    offset = instant.astimezone(timezone(timedelta(hours=-3)))
    assert (
        Clock(lambda: instant, lambda: 0).stamp()
        == Clock(lambda: offset, lambda: 0).stamp()
    )
    with pytest.raises(ValueError):
        Clock(lambda: datetime(2026, 1, 1)).stamp()


def test_privacy(tmp_path, capsys):
    for _ in range(6):
        error = DomainError("segredo-isca", private={"prompt": "texto-isca"})
        print(error, error.public())
        error.record(tmp_path, limit=100)
    files = list(tmp_path.glob("errors.log*"))
    assert len(files) == 4
    assert (
        json.loads((tmp_path / "errors.log").read_text(encoding="utf-8"))
        == error.public()
    )
    out = capsys.readouterr()
    assert "isca" not in out.out + out.err + "".join(
        f.read_text(encoding="utf-8") for f in files
    )
