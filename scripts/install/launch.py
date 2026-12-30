"""Entrada comum para iniciar a versão ativa ou executar uma ação da CLI."""

import os
from pathlib import Path
import sqlite3
from contextlib import closing
import socket
import sys
import subprocess


def launch(home: Path, args: list[str]) -> int:
    with closing(sqlite3.connect(home / "gate.sqlite", timeout=0)) as gate:
        gate.execute("BEGIN")
        gate.execute("SELECT count(*) FROM sqlite_master").fetchone()
        return run(home, args)


def run(home: Path, args: list[str]) -> int:
    version, state = ((home / "current").read_text().splitlines() + ["data"])[:2]
    if not state or Path(state).name != state or state in {".", ".."}:
        raise SystemExit("Estado inválido")
    if not version or Path(version).name != version or version in {".", ".."}:
        raise SystemExit("Versão inválida")
    folder = home / "versions" / version
    py = folder / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    if not py.is_file() or not (folder / "kit.sha256").is_file():
        raise SystemExit("Instalação incompleta")
    env = dict(
        os.environ,
        ROTALM_STATE=str(home / state),
        HF_HUB_OFFLINE="1",
        HF_HUB_DISABLE_TELEMETRY="1",
        PYTHONUTF8="1",
    )
    if not args:
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]
        print("Encerre com Ctrl+C e aguarde o fechamento dos workers.", flush=True)
        args = ["serve", "--port", str(port)]
    cmd = [str(py), "-I", "-X", "utf8", "-m", "rotalm", *args]
    process = subprocess.Popen(cmd, env=env)
    while True:
        try:
            return process.wait()
        except KeyboardInterrupt:
            continue


if __name__ == "__main__":
    sys.exit(launch(Path(sys.argv[1]).resolve(), sys.argv[2:]))
