"""Gera o kit da mesma plataforma em pasta nova, sem incluir o estado local."""

from pathlib import Path
import argparse
import json
import os
import subprocess
import shutil
import sys
import tomllib
import tempfile
from install import digest, target

ROOT = Path(__file__).resolve().parents[2]
EXAMPLES = (
    "replay-mini.json",
    "replay-e1.json",
    "pareado.json",
    "granite-cpu.json",
    "public/manual.jsonl",
    "costs-synthetic.json",
)


def build(out: Path, profile: str, cache: Path | None) -> None:
    platform = target()
    out.mkdir(parents=True)
    uv = os.environ.get("UV", "uv")
    version = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))[
        "project"
    ]["version"]
    with tempfile.TemporaryDirectory() as tmp:
        stage = Path(tmp)
        src = stage / "src" / "rotalm"
        for path in (ROOT / "src" / "rotalm").rglob("*"):
            if path.suffix == ".py" or path.name in ("events-v1.json", "v1.json"):
                dest = stage / path.relative_to(ROOT)
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(path, dest)
        shutil.copyfile(ROOT / "pyproject.toml", stage / "pyproject.toml")
        for name in EXAMPLES:
            for parent in [src, out]:
                dest = parent / "examples" / name
                dest.parent.mkdir(exist_ok=True, parents=True)
                shutil.copyfile(ROOT / "examples" / name, dest)
        assets = ROOT / "web/dist"
        if not (assets / "index.html").is_file():
            raise SystemExit("Compile a interface")
        for path in assets.rglob("*"):
            if path.is_file():
                if (
                    path.suffix
                    not in {".html", ".js", ".css", ".woff", ".woff2", ".svg"}
                    or path.is_symlink()
                ):
                    raise ValueError(path.name)
                dest = src / "api/static" / path.relative_to(assets)
                dest.parent.mkdir(exist_ok=True, parents=True)
                shutil.copyfile(path, dest)
        subprocess.run(
            [sys.executable, ROOT / "scripts/components.py", out], check=True
        )
        shutil.copyfile(out / "THIRD-PARTY.txt", src / "THIRD-PARTY.txt")
        subprocess.run(
            [uv, "build", "--offline", "--wheel", "--out-dir", stage / "dist"],
            cwd=stage,
            check=True,
        )
        for wheel in (stage / "dist").glob("*.whl"):
            shutil.copyfile(wheel, out / wheel.name)
        req = stage / "requirements.txt"
        extras = [] if profile == "offline" else ["--extra", profile]
        subprocess.run(
            [
                uv,
                "export",
                "--offline",
                "--quiet",
                "--frozen",
                "--no-dev",
                "--no-emit-project",
                *extras,
                "--output-file",
                req,
            ],
            cwd=ROOT,
            check=True,
        )
        flags = ["--no-index", "--find-links", str(cache)] if cache else []
        if profile != "offline" and not cache:
            flags.extend(
                [
                    "--extra-index-url",
                    "https://download.pytorch.org/whl/"
                    + ("cpu" if profile == "cpu" else "cu128"),
                ]
            )
        subprocess.run(
            [
                os.environ.get("ROTALM_PYTHON", sys.executable),
                "-I",
                "-m",
                "pip",
                "--isolated",
                "download",
                "--disable-pip-version-check",
                "--no-deps",
                "--require-hashes",
                "--only-binary=:all:",
                *flags,
                "--dest",
                out / "wheels",
                "-r",
                req,
            ],
            check=True,
        )
    for name in ("install.py", "launch.py", "install.ps1", "install.sh"):
        shutil.copyfile(ROOT / "scripts/install" / name, out / name)
    shutil.copyfile(ROOT / "scripts/maintenance/manage.py", out / "manage.py")
    files = {
        p.relative_to(out).as_posix(): digest(p)
        for p in sorted(out.rglob("*"))
        if p.is_file()
    }
    (out / "kit.json").write_bytes(
        json.dumps(
            dict(platform=platform, version=version, profile=profile, files=files),
            sort_keys=True,
            indent=2,
        ).encode()
    )


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("out", type=Path)
    ap.add_argument("--profile", choices=["offline", "cpu", "cuda"], default="offline")
    ap.add_argument("--cache", type=Path)
    args = ap.parse_args()
    build(args.out.resolve(), args.profile, args.cache)
