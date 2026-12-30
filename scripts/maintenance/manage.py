"""Manutenção local executada pelo Python do ambiente instalado."""

import argparse
from collections.abc import Iterator
from contextlib import contextmanager, closing
import json
import os
from pathlib import Path
import re
import shutil
import sqlite3
import subprocess
import tempfile
from time import monotonic
from uuid import uuid4
from hashlib import sha256
from rotalm.storage.catalog import Catalog, NEXT
from rotalm.config.schema import Settings


def child(root: Path, name: str) -> Path:
    if not re.fullmatch("[a-zA-Z0-9_-][a-zA-Z0-9_.-]*", name):
        raise ValueError("Identificador inválido")
    path = root / name
    if (
        path.resolve().parent != root.resolve()
        or path.is_symlink()
        or path.is_junction()
    ):
        raise ValueError("Redirecionamento inválido")
    return path


@contextmanager
def exclusive(home: Path) -> Iterator[None]:
    with closing(sqlite3.connect(home / "gate.sqlite", timeout=0)) as gate:
        gate.execute("BEGIN EXCLUSIVE")
        yield


def idle(db: Catalog) -> None:
    with db.connect() as c:
        if any(r[0] in NEXT for r in c.execute("SELECT state FROM runs")):
            raise ValueError("Há gravações ou campanha pendente")
        if (
            c.execute("PRAGMA integrity_check").fetchone()[0] != "ok"
            or c.execute("PRAGMA foreign_key_check").fetchone()
        ):
            raise ValueError("Catálogo inválido")


def hashes(root: Path) -> dict[str, str]:
    files = {}
    for p in sorted(root.rglob("*")):
        if (
            p.is_symlink()
            or p.is_junction()
            or not p.resolve().is_relative_to(root.resolve())
        ):
            raise ValueError("Link recusado")
        if (
            p.is_file()
            and p != root / "backup.json"
            and p.name not in ("catalog.sqlite-wal", "catalog.sqlite-shm")
        ):
            files[p.relative_to(root).as_posix()] = sha256(p.read_bytes()).hexdigest()
    return files


def snapshot(db: Catalog, dest: Path, version: str) -> None:
    idle(db)
    if dest.resolve().is_relative_to(db.root):
        raise ValueError("Destino dentro do estado")
    db.backup(dest)
    for p in [db.root / "config.json", *(db.root / "campaigns").glob("*/*.json")]:
        if not p.is_file():
            continue
        if p.name != "config.json" and not re.fullmatch(
            r"(plan|checkpoint|attempt-[a-f0-9]{32})\.json", p.name
        ):
            continue
        if not p.resolve().is_relative_to(db.root) or p.is_symlink():
            raise ValueError("Origem inválida")
        target = dest / p.relative_to(db.root)
        target.parent.mkdir(exist_ok=True, parents=True)
        shutil.copyfile(p, target)
    (dest / "backup.json").write_text(
        json.dumps(dict(schema=1, version=version, files=hashes(dest)), sort_keys=True)
    )


def restore(backup: Path, dest: Path) -> str:
    if any((backup / f"catalog.sqlite-{suffix}").exists() for suffix in ("wal", "shm")):
        raise ValueError("Snapshot em uso")
    meta = json.loads((backup / "backup.json").read_text())
    if meta["schema"] != 1 or hashes(backup) != meta["files"]:
        raise ValueError("Backup divergente")
    dest.mkdir(mode=0o700)
    for name in meta["files"]:
        path = dest / name
        path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(backup / name, path)
    if hashes(dest) != meta["files"]:
        raise ValueError("Cópia divergente")
    db = Catalog(dest)
    idle(db)
    with db.connect() as c:
        for run, key in c.execute(
            "SELECT run_id,id FROM artifacts WHERE id NOT IN (SELECT id FROM trash)"
        ):
            db.read(run, key)
    config = dest / "config.json"
    if config.exists():
        settings = Settings.model_validate_json(config.read_bytes())
        config.write_text(settings.canonical(), encoding="utf-8")
    return str(meta["version"])


def smoke(folder: Path, root: Path) -> None:
    py = folder / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    if not (folder / "kit.sha256").is_file():
        raise ValueError("Versão incompleta")
    with tempfile.TemporaryDirectory() as tmp:
        for state, args in [(root, ["inventory"]), (Path(tmp), ["demo", "--offline"])]:
            subprocess.run(
                [py, "-I", "-m", "rotalm", *args],
                cwd=tmp,
                env=dict(os.environ, ROTALM_STATE=str(state)),
                stdout=subprocess.DEVNULL,
                check=True,
                timeout=180,
            )


def maintain(home: Path, action: str, backup: Path, version: str | None) -> None:
    with exclusive(home):
        pointer = home / "current"
        active, state = (pointer.read_text().splitlines() + ["data"])[:2]
        db = Catalog(child(home, state))
        idle(db)
        if action == "uninstall":
            if not version or version == active:
                raise ValueError("Escolha uma versão inativa")
            folder = child(home / "versions", version)
            if not (folder / "kit.sha256").is_file():
                raise ValueError("Não é instalação gerenciada")
            shutil.rmtree(folder)
            return
        if action in ("backup", "activate"):
            snapshot(db, backup, active)
            if action == "backup":
                return
            if not version:
                raise ValueError("Informe a versão")
        new = home / ("state-" + uuid4().hex)
        previous = restore(backup, new)
        target = version if action == "activate" and version else previous
        smoke(child(home / "versions", target), new)
        temp = home / ("pointer-" + uuid4().hex)
        temp.write_text(target + "\n" + new.name)
        os.replace(temp, pointer)
        print("Ativa", target, "estado", new.name)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("home", type=Path)
    ap.add_argument("action", choices=["backup", "activate", "rollback", "uninstall"])
    ap.add_argument("backup", type=Path)
    ap.add_argument("--version")
    args = ap.parse_args()
    start = monotonic()
    maintain(args.home.resolve(), args.action, args.backup.resolve(), args.version)
    print("Segundos", round(monotonic() - start, 3))
