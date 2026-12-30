"""Instalação offline por usuário. Executar com CPython 3.12."""

import json
import os
from pathlib import Path
import platform
import subprocess
import sys
import tempfile
from hashlib import sha256
import argparse
import shutil


def target() -> str:
    if (
        sys.version_info[:2] != (3, 12)
        or sys.implementation.name != "cpython"
        or (sys.platform, platform.machine())
        not in {("win32", "AMD64"), ("linux", "x86_64")}
        or sys.maxsize <= 2**32
    ):
        raise SystemExit("Requer CPython 3.12 x64 para Windows ou Linux")
    return sys.platform + "-" + platform.machine()


def digest(path: Path) -> str:
    with path.open("rb") as f:
        h = sha256()
        for block in iter(lambda: f.read(1048576), b""):
            h.update(block)
        return h.hexdigest()


def python(folder: Path) -> Path:
    return folder / ("Scripts/python.exe" if os.name == "nt" else "bin/python")


def smoke(py: Path) -> None:
    with tempfile.TemporaryDirectory() as tmp:
        env = dict(
            os.environ,
            ROTALM_STATE=tmp,
            HF_HUB_OFFLINE="1",
            HF_HUB_DISABLE_TELEMETRY="1",
            PYTHONUTF8="1",
        )
        for args in (["--help"], ["doctor", "--json"], ["demo", "--offline"]):
            subprocess.run(
                [py, "-I", "-m", "rotalm", *args],
                check=True,
                cwd=tmp,
                env=env,
                stdout=subprocess.DEVNULL,
                timeout=180,
            )


def install(kit: Path, home: Path, profile: str) -> Path:
    meta = json.loads((kit / "kit.json").read_text(encoding="utf-8"))
    if meta["platform"] != target() or meta["profile"] != profile:
        raise SystemExit("Kit de plataforma ou perfil diferente")
    for name, checksum in meta["files"].items():
        path = kit / name
        if not path.resolve().is_relative_to(kit.resolve()) or digest(path) != checksum:
            raise SystemExit("Integridade inválida")
    key = str(meta["version"]) + "-" + profile + "-" + digest(kit / "kit.json")[:12]
    if Path(key).name != key:
        raise SystemExit("Versão inválida")
    folder = home / "versions" / key
    py = python(folder)
    if not folder.exists():
        folder.mkdir(parents=True, mode=0o700)
        try:
            subprocess.run([sys.executable, "-I", "-m", "venv", folder], check=True)
            wheels = [kit / name for name in meta["files"] if name.endswith(".whl")]
            subprocess.run(
                [
                    py,
                    "-I",
                    "-m",
                    "pip",
                    "--isolated",
                    "install",
                    "--no-index",
                    "--no-deps",
                    "--no-compile",
                    *wheels,
                ],
                check=True,
            )
            subprocess.run([py, "-I", "-m", "pip", "--isolated", "check"], check=True)
            (folder / "kit.sha256").write_text(digest(kit / "kit.json"))
        except BaseException:
            shutil.rmtree(folder)
            raise
    if (folder / "kit.sha256").read_text() != digest(kit / "kit.json"):
        raise SystemExit("Diretório de versão incompatível")
    smoke(py)
    active = home / "current"
    if not active.exists():
        with active.open("x") as f:
            f.write(key)
    print("Versão testada", key)
    print("Ambiente", folder)
    if active.read_text().splitlines()[0] != key:
        print("Versão anterior preservada. Use a manutenção para ativar.")
    return folder


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("home", type=Path)
    parser.add_argument(
        "profile", choices=["offline", "cpu", "cuda"], default="offline", nargs="?"
    )
    args = parser.parse_args()
    install(Path(__file__).resolve().parent, args.home.resolve(), args.profile)
