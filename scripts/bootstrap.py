"""Bootstrap por perfil. Não modifica o interpretador do operador."""

import argparse
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]


def require_python(info: tuple[int, ...]) -> None:
    if info[:2] != (3, 12):
        raise SystemExit("É necessário Python 3.12. Defina ROTALM_PYTHON.")


def main() -> None:
    require_python(sys.version_info[:2])
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "profile", choices=["basic", "dev", "cpu", "cuda"], nargs="?", default="dev"
    )
    args = parser.parse_args()
    tools = ROOT / ".local/tools"
    uv = tools / ("bin/uv.exe" if os.name == "nt" else "bin/uv")
    if not uv.exists():
        subprocess.run(
            [
                sys.executable,
                "-m",
                "pip",
                "install",
                "--no-cache-dir",
                "--target",
                str(tools),
                "uv==0.8.22",
            ],
            check=True,
        )
    suffix = "" if args.profile == "dev" else "-" + args.profile
    target = ROOT / (".venv" + suffix)
    if target.exists() and not (target / "pyvenv.cfg").is_file():
        raise SystemExit(f"Destino ocupado: {target.name}")
    command = [str(uv), "sync", "--locked", "--python", sys.executable, "--inexact"]
    if args.profile != "basic":
        command.extend(["--extra", args.profile])
    env = dict(
        os.environ,
        UV_PROJECT_ENVIRONMENT=str(target),
        UV_CACHE_DIR=str(ROOT / ".local/cache"),
        UV_PYTHON_DOWNLOADS="never",
    )
    subprocess.run(command, cwd=ROOT, check=True, env=env)


if __name__ == "__main__":
    main()
