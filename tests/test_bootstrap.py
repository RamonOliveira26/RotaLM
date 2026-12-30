import runpy
import subprocess
import sys
from importlib.metadata import version
from pathlib import Path

import pytest


def test_python_boundary():
    require = runpy.run_path("scripts/bootstrap.py")["require_python"]
    require((3, 12, 0))
    for invalid in [(3, 11), (3, 13)]:
        with pytest.raises(SystemExit, match="3.12"):
            require(invalid)


def test_entry_points(tmp_path):
    work = tmp_path / "pasta com espaços"
    work.mkdir()
    expected = f"rotalm {version('rotalm')}"
    for cmd in [
        [sys.executable, "-m", "rotalm"],
        [str(Path(sys.executable).with_name("rotalm" + Path(sys.executable).suffix))],
    ]:
        assert (
            subprocess.check_output([*cmd, "--version"], cwd=work, text=True).strip()
            == expected
        )


def test_light_help():
    code = """
import sys, atexit
def guard(event, args):
    if event.startswith('socket.') or (event == 'import' and args[0] == 'torch'):
        raise AssertionError(event)
sys.addaudithook(guard)
from rotalm.cli import main
main(['--help'])
"""
    assert b"--version" in subprocess.check_output([sys.executable, "-c", code])
