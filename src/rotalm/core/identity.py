import hashlib
import json
import math
import os
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
import subprocess
import time
from uuid import uuid4


def new_id() -> str:
    return uuid4().hex


def canonical(value: object) -> bytes:
    def normalize(item: object) -> object:
        if isinstance(item, dict):
            if not all(isinstance(key, str) for key in item):
                raise ValueError("Chaves textuais obrigatórias")
            return {key: normalize(v) for key, v in item.items()}
        if isinstance(item, (list, tuple)):
            return [normalize(v) for v in item]
        if isinstance(item, float) and math.isfinite(item) and item.is_integer():
            return int(item)
        return item

    return json.dumps(
        normalize(value),
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    ).encode("utf-8")


def fingerprint(value: object) -> str:
    return hashlib.sha256(canonical(value)).hexdigest()


def quantity(value: int, unit: str) -> dict[str, int]:
    units = {
        "B": ("bytes", 1),
        "KiB": ("bytes", 1024),
        "MiB": ("bytes", 1024**2),
        "ns": ("ns", 1),
        "ms": ("ns", 10**6),
        "s": ("ns", 10**9),
    }
    if type(value) is not int or value < 0 or unit not in units:
        raise ValueError("Quantidade inválida")
    name, scale = units[unit]
    return {name: value * scale}


def derive(seed: int, component: str) -> int:
    if not component.strip() or type(seed) is not int or seed < 0:
        raise ValueError("Semente ou componente inválido")
    return int(fingerprint(["rotalm-v1", seed, component])[:8], 16)


def revision(root: Path, datasets: Mapping[str, str]) -> dict[str, object]:
    def git(*args: str) -> str:
        return subprocess.check_output(
            ["git", *args],
            cwd=root,
            timeout=5,
            stderr=subprocess.DEVNULL,
            text=True,
            encoding="utf-8",
        ).strip()

    try:
        head, dirty = git("rev-parse", "HEAD"), bool(git("status", "--porcelain"))
    except (OSError, subprocess.SubprocessError):
        return {
            "commit": None,
            "dirty": None,
            "reason": "Git indisponível",
            "data": dict(datasets),
        }
    return {"commit": head, "dirty": dirty, "data": dict(datasets)}


@dataclass(frozen=True)
class Clock:
    wall: Callable[[], datetime] = lambda: datetime.now(UTC)
    tick: Callable[[], int] = time.monotonic_ns

    def stamp(self) -> dict[str, str | int]:
        dt = self.wall()
        if dt.utcoffset() is None:
            raise ValueError("Informe o fuso")
        return {
            "utc": dt.astimezone(UTC).isoformat(),
            "monotonic_ns": self.tick(),
            "pid": os.getpid(),
        }
