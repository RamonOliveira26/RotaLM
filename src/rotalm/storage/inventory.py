"""Lixeira lógica local. Tombstones mantêm a identidade do último manifesto."""

from argparse import Namespace
import hashlib
import json
from typing import Any
from rotalm.core.analysis import manifest
from rotalm.core.errors import DomainError
from rotalm.storage.catalog import Catalog, NEXT


def inventory(db: Catalog) -> list[dict[str, Any]]:
    rows = []
    with db.connect() as con:
        for r in con.execute("SELECT id,state,created FROM runs ORDER BY created DESC"):
            run = r["id"]
            files = [
                dict(a)
                for a in con.execute(
                    "SELECT a.id,a.size,t.purged FROM artifacts a LEFT JOIN trash t ON t.id=a.id WHERE run_id=? AND coalesce(purged,0)=0 ORDER BY a.rowid",
                    (run,),
                )
            ]
            meta: dict[str, Any] = {}
            if r["state"] == "succeeded":
                try:
                    meta = manifest(db, run)
                except (DomainError, ValueError, KeyError):
                    pass
            config = {
                k: meta[k]
                for k in (
                    "capacity",
                    "precision",
                    "device",
                    "tau",
                    "execution",
                    "max_new_tokens",
                    "mode",
                    "revision",
                    "schema_version",
                    "sha256",
                )
                if k in meta
            }
            private = meta.get("profile") == "granite-cpu" and not meta.get("example")
            rows.append(
                dict(
                    r,
                    source=meta.get("source") or "—",
                    model=meta.get("profile")
                    or ("manual" if meta.get("steps") else "—"),
                    policy=meta.get("policy") or "—",
                    config=config,
                    files=files,
                    size=sum(x["size"] for x in files),
                    block="Entrada privada ausente"
                    if private
                    else "Resultado indisponível"
                    if not meta
                    else "Arquivo na lixeira"
                    if any(x["purged"] == 0 for x in files)
                    else "",
                )
            )
    return rows


def discard(
    db: Catalog, run: str, key: str, action: str = "preview", confirm: str = ""
) -> dict[str, Any]:
    path = db._path(run, key)
    with db.connect(True) as con:
        state = db._state(con, run)
        row = con.execute(
            "SELECT a.digest,a.size,t.purged FROM artifacts a LEFT JOIN trash t ON t.id=a.id WHERE run_id=? AND a.id=?",
            (run, key),
        ).fetchone()
        if not row or row["purged"] or not path.is_file() or path.stat().st_nlink != 1:
            raise DomainError("RESOURCE")
        with path.open("rb") as stream:
            if hashlib.file_digest(stream, "sha256").hexdigest() != row["digest"]:
                raise DomainError("INTEGRITY")
        deps = [
            r[0]
            for r in con.execute("SELECT run_id FROM attempts WHERE previous=?", (run,))
        ]
        active = state in NEXT or any(db._state(con, d) in NEXT for d in deps)
        main = con.execute(
            "SELECT id FROM artifacts WHERE run_id=? ORDER BY rowid DESC LIMIT 1",
            (run,),
        ).fetchone()[0]
        if key != main:
            deps.append(main)
        allowed = (
            [] if active else ["restore", "purge"] if row["purged"] == 0 else ["trash"]
        )
        if action != "preview":
            if action not in allowed or confirm != action + " " + key:
                raise DomainError("CONFIG")
            con.execute(
                "CREATE TABLE IF NOT EXISTS disposal_log(artifact TEXT, action TEXT, utc TEXT DEFAULT CURRENT_TIMESTAMP)"
            )
            con.execute(
                "INSERT INTO disposal_log(artifact,action) VALUES(?,?)", (key, action)
            )
            if action == "trash":
                con.execute("INSERT INTO trash(id) VALUES(?)", (key,))
            elif action == "restore":
                con.execute("DELETE FROM trash WHERE id=?", (key,))
            else:
                con.execute("UPDATE trash SET purged=1 WHERE id=?", (key,))
                path.unlink()
        return dict(
            id=key, action=action, bytes=row["size"], dependencies=deps, allowed=allowed
        )


def command(args: Namespace) -> int:
    from rotalm.model.registry import state_root

    try:
        db = Catalog(state_root().parent)
        print(
            json.dumps(
                inventory(db)
                if args.command == "inventory"
                else discard(db, args.run, args.key, args.action, args.confirm)
            )
        )
        return 0
    except DomainError as e:
        print(json.dumps(e.public()))
        return e.status
