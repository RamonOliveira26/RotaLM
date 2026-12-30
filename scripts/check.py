"""Verificador local e de CI."""

import argparse
from pathlib import Path
import json
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]


def execute(
    commands: dict[str, list[str]],
    timeout: float,
    cwd: Path = ROOT,
    report: Path | None = None,
) -> int:
    states: dict[str, str] = {}
    for name, command in commands.items():
        try:
            result = subprocess.run(command, cwd=cwd, timeout=timeout, shell=False)
            states[name] = "pass" if result.returncode == 0 else "fail"
        except subprocess.TimeoutExpired:
            states[name] = "timeout"
        except OSError:
            states[name] = "indisponível"
    payload = json.dumps(states, ensure_ascii=False)
    print(payload)
    if report:
        report.parent.mkdir(parents=True, exist_ok=True)
        report.write_text(payload, encoding="utf-8")
    return int(any(v != "pass" for v in states.values()))


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("profile", choices=["quick", "block"])
    parser.add_argument("--report", type=Path)
    args = parser.parse_args()
    py = [sys.executable, "-m"]
    roots = ["src", "scripts", "tests"]
    commands = {
        "formato": py + ["ruff", "format", "--check", *roots],
        "lint": py + ["ruff", "check", *roots],
        "tipos": py + ["mypy", "--strict", "src", "scripts"],
        "testes": py + ["pytest", "-q", "-rs", "--strict-markers"],
    }
    if args.profile == "block":
        commands["testes"].append("--with-slow")
    return execute(
        commands, 180 if args.profile == "quick" else 900, report=args.report
    )


if __name__ == "__main__":
    raise SystemExit(main())
