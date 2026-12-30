"""Matriz da candidata. Tudo que é gerado permanece local."""

import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile
from xml.etree import ElementTree

BASE = (
    "manual",
    "integration",
    "browser",
    "privacy",
    "wheel",
    "rebuild",
    "integrity",
    "bundle",
)
ROOT = Path(__file__).resolve().parents[1]


def verdict(rows: dict[str, str], profile: str) -> str:
    required = (
        BASE
        if profile == "offline"
        else BASE + (profile, "weights", "generation", "parity", "exact", "real_report")
    )
    if any(rows.get(k) == "fail" for k in required):
        return "fail"
    if not all(rows.get(k) == "pass" for k in required):
        return "blocked_external"
    return "pass"


def digest(p: Path) -> str:
    with p.open("rb") as f:
        h = sha256()
        for chunk in iter(lambda: f.read(1048576), b""):
            h.update(chunk)
    return h.hexdigest()


def inspect(kit: Path) -> str:
    files = json.loads((kit / "kit.json").read_text())["files"]
    actual = {
        p.relative_to(kit).as_posix(): digest(p)
        for p in sorted(kit.rglob("*"))
        if p.is_file() and p.name != "kit.json"
    }
    if files != actual:
        raise ValueError("Divergência no kit")
    (wheel,) = kit.glob("rotalm-*.whl")
    with ZipFile(wheel) as z:
        names = set(z.namelist())
        if (
            z.testzip()
            or len(names) != len(z.namelist())
            or not {
                "rotalm/examples/public/manual.jsonl",
                "rotalm/api/static/index.html",
                "rotalm/storage/catalog.py",
                "rotalm/THIRD-PARTY.txt",
            }
            <= names
        ):
            raise ValueError("Wheel incompleto")
        for name in names:
            path = Path(name)
            if path.is_absolute() or ".." in path.parts or "\\" in name:
                raise ValueError("Caminho inválido")
            if name.startswith("rotalm/"):
                if path.suffix not in {
                    ".py",
                    ".json",
                    ".jsonl",
                    ".svg",
                    ".html",
                    ".woff",
                    ".woff2",
                    ".css",
                    ".js",
                    ".txt",
                }:
                    raise ValueError("Extensão inesperada")
                if (
                    path.suffix == ".py"
                    and z.read(name) != (ROOT / "src" / name).read_bytes()
                ):
                    raise ValueError("Fonte divergente")
            elif ".dist-info/" not in name:
                raise ValueError("Conteúdo inesperado")
            if any(
                marker in z.read(name)
                for marker in (
                    str(Path.home()).encode(),
                    b"PRIVATE KEY-----",
                    b"input-private-test",
                )
            ):
                raise ValueError("Conteúdo privado")
    return digest(wheel)


def execute(kit: Path, dest: Path) -> dict[str, str]:
    dest.mkdir(parents=True, exist_ok=True)
    rows: dict[str, str] = {}
    py = sys.executable
    digest1 = inspect(kit)
    with TemporaryDirectory() as temp:
        folder = Path(temp)
        other = folder / "second"
        subprocess.run(
            [py, "scripts/install/kit.py", other, "--cache", kit / "wheels"],
            check=True,
            stdout=subprocess.DEVNULL,
        )
        rows["rebuild"] = (
            "pass"
            if inspect(other) == digest1
            and digest(kit / "kit.json") == digest(other / "kit.json")
            else "fail"
        )
        home = folder / "Rota teste"
        subprocess.run(
            [
                os.environ.get("ROTALM_PYTHON", py),
                "-I",
                kit / "install.py",
                home,
                "offline",
            ],
            cwd=temp,
            check=True,
            stdout=subprocess.DEVNULL,
        )
        installed = (
            home
            / "versions"
            / (home / "current").read_text()
            / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
        )
        subprocess.run(
            [installed, "-I", ROOT / "scripts/install/smoke.py"], cwd=temp, check=True
        )
        rows["wheel"] = "pass"
        for profile in ("offline", "cpu", "cuda"):
            r = subprocess.run(
                [installed, "-I", "-m", "rotalm", "verify", "--profile", profile],
                capture_output=True,
                cwd=temp,
                env=dict(os.environ, ROTALM_STATE=str(folder / "clean")),
            )
            result = json.loads(r.stdout)
            if profile == "offline":
                rows.update(result["checks"])
            else:
                rows[profile] = result["status"]
    for group, tests in {
        "integration": [
            "tests/test_replay.py",
            "tests/test_api.py",
            "tests/test_queue.py",
            "tests/test_maintenance.py",
            "tests/test_bundle.py::test_bundle",
            "tests/test_release_matrix.py",
        ],
        "privacy": ["tests/test_privacy_boundary.py"],
    }.items():
        xml = dest / (group + ".xml")
        r = subprocess.run([py, "-m", "pytest", "-q", *tests, "--junitxml", xml])
        cases = ElementTree.parse(xml).findall(".//testcase")
        rows[group] = (
            "fail"
            if r.returncode
            else "pass"
            if cases and all(c.find("skipped") is None for c in cases)
            else "skipped"
        )
    rows["browser"] = browser(dest)
    return rows


def browser(dest: Path) -> str:
    npm = shutil.which("npm")
    if npm:
        r = subprocess.run(
            [
                npm,
                "--silent",
                "--prefix",
                "web",
                "test",
                "--",
                "privacy.spec.ts",
                "journey.spec.ts",
                "--grep",
                "primeira visita|dados efêmeros",
                "--reporter=json",
            ],
            capture_output=True,
            env=dict(os.environ, ROTALM_PYTHON=sys.executable),
        )
        if r.returncode:
            (dest / "browser-failure.log").write_bytes(r.stdout + r.stderr)
            return "fail"
        else:
            stats = json.loads(r.stdout)["stats"]
            return (
                "pass"
                if stats["expected"] == 2 and stats["skipped"] == 0
                else "skipped"
            )
    return "blocked_external"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("kit", type=Path)
    ap.add_argument("dest", type=Path)
    args = ap.parse_args()
    dest = args.dest.resolve()
    kit = args.kit.resolve()
    dest.mkdir(parents=True, exist_ok=True)
    rows = execute(kit, dest)
    matrix = {k: verdict(rows, k) for k in ("offline", "cpu", "cuda")}
    evidence = dict(
        system=platform.system(),
        machine=platform.machine(),
        python=platform.python_version(),
        wheel=inspect(kit),
        checks=rows,
        profiles=matrix,
    )
    (dest / "matrix.json").write_text(json.dumps(evidence, indent=2))
    print(json.dumps(evidence))
    return int(matrix["offline"] != "pass")


if __name__ == "__main__":
    sys.exit(main())
