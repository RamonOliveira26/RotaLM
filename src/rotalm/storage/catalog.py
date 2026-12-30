"""Catálogo local. Um arquivo de artefato só é visível após commit."""

from collections.abc import Callable, Iterator
from contextlib import closing, contextmanager
import hashlib
import os
from pathlib import Path
import re
import sqlite3

from rotalm.core.errors import DomainError
from rotalm.core.identity import Clock, new_id

SCHEMA = """
BEGIN IMMEDIATE;
CREATE TABLE IF NOT EXISTS models(id TEXT PRIMARY KEY, revision TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS datasets(id TEXT PRIMARY KEY, digest TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS policies(id TEXT PRIMARY KEY, digest TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS runs(
 id TEXT PRIMARY KEY, state TEXT NOT NULL, created TEXT NOT NULL,
 model_id TEXT REFERENCES models, dataset_id TEXT REFERENCES datasets,
 policy_id TEXT REFERENCES policies);
CREATE TABLE IF NOT EXISTS attempts(
 run_id TEXT PRIMARY KEY REFERENCES runs, previous TEXT REFERENCES runs);
CREATE TABLE IF NOT EXISTS events(
 seq INTEGER PRIMARY KEY, run_id TEXT REFERENCES runs NOT NULL, utc TEXT NOT NULL,
 state TEXT NOT NULL, reason TEXT);
CREATE TABLE IF NOT EXISTS artifacts(
 id TEXT PRIMARY KEY, run_id TEXT REFERENCES runs NOT NULL,
 digest TEXT NOT NULL, size INTEGER NOT NULL CHECK(size>=0));
CREATE INDEX IF NOT EXISTS events_run ON events(run_id,seq);
CREATE INDEX IF NOT EXISTS artifacts_run ON artifacts(run_id);
CREATE INDEX IF NOT EXISTS runs_state ON runs(state,created);
PRAGMA user_version=1;
COMMIT;
"""

NEXT = {
    "queued": {"preparing", "blocked", "cancel_requested"},
    "preparing": {"running", "blocked", "failed", "interrupted", "cancel_requested"},
    "running": {"finalizing", "failed", "cancel_requested", "interrupted"},
    "finalizing": {"succeeded", "failed", "interrupted", "cancel_requested"},
    "cancel_requested": {"cancelled", "interrupted", "failed"},
}


class Catalog:
    def __init__(self, root: Path, quota: int = 64 * 1024**2) -> None:
        self.root = root.resolve()
        self.root.mkdir(mode=0o700, exist_ok=True, parents=True)
        self.quota = quota
        self.db = self.root / "catalog.sqlite"
        if self.db.is_symlink():
            raise DomainError("INTEGRITY")
        with self.connect() as db:
            db.execute("PRAGMA journal_mode=WAL")
            version = db.execute("PRAGMA user_version").fetchone()[0]
            if version > 1:
                raise DomainError("INTEGRITY")
            if not version:
                db.executescript(SCHEMA)
            db.execute(
                "CREATE TABLE IF NOT EXISTS trash(id TEXT PRIMARY KEY REFERENCES artifacts, purged INTEGER NOT NULL DEFAULT 0)"
            )

    @contextmanager
    def connect(self, write: bool = False) -> Iterator[sqlite3.Connection]:
        with closing(sqlite3.connect(self.db, timeout=5)) as db, db:
            db.row_factory = sqlite3.Row
            db.execute("PRAGMA foreign_keys=ON")
            if write:
                db.execute("BEGIN IMMEDIATE")
            yield db

    def create(self, previous: str | None = None) -> str:
        run = new_id()
        now = Clock().stamp()["utc"]
        with self.connect(True) as db:
            if previous and self._state(db, previous) in NEXT:
                raise DomainError("CONFIG")
            db.execute(
                "INSERT INTO runs(id,state,created) VALUES(?,'queued',?)", (run, now)
            )
            db.execute("INSERT INTO attempts VALUES(?,?)", (run, previous))
            db.execute(
                "INSERT INTO events(run_id,utc,state) VALUES(?,?,'queued')", (run, now)
            )
        return run

    @staticmethod
    def _state(db: sqlite3.Connection, run: str) -> str:
        row = db.execute("SELECT state FROM runs WHERE id=?", (run,)).fetchone()
        if row is None:
            raise DomainError("RESOURCE")
        return str(row[0])

    def transition(self, run: str, state: str, reason: str | None = None) -> None:
        if reason is not None and reason not in {
            "user",
            "shutdown",
            "resource",
            "integrity",
            "internal",
        }:
            raise DomainError("CONFIG")
        with self.connect(True) as db:
            if state not in NEXT.get(self._state(db, run), set()):
                raise DomainError("CONFIG")
            if (
                state in {"failed", "blocked", "interrupted", "cancel_requested"}
                and not reason
            ):
                raise DomainError("CONFIG")
            db.execute("UPDATE runs SET state=? WHERE id=?", (state, run))
            db.execute(
                "INSERT INTO events(run_id,utc,state,reason) VALUES(?,?,?,?)",
                (run, Clock().stamp()["utc"], state, reason),
            )

    def _path(self, run: str, key: str) -> Path:
        if not all(re.fullmatch("[a-f0-9]{32}", part) for part in (run, key)):
            raise DomainError("INTEGRITY")
        file = self.root / run / key
        if file.resolve() != file or file.is_symlink() or file.parent.is_symlink():
            raise DomainError("INTEGRITY")
        return file

    def publish(
        self, run: str, data: bytes, *, cancelled: Callable[[], bool] = lambda: False
    ) -> str:
        if len(data) > self.quota:
            raise DomainError("RESOURCE")
        key = new_id()
        target = self._path(run, key)
        stage = target.with_suffix(".part")
        digest = hashlib.sha256(data).hexdigest()
        with self.connect() as db:
            self._state(db, run)
        target.parent.mkdir(mode=0o700, exist_ok=True)
        try:
            with stage.open("xb") as stream:
                stream.write(data)
                stream.flush()
                os.fsync(stream.fileno())
            with stage.open("rb") as source:
                if hashlib.file_digest(source, "sha256").hexdigest() != digest:
                    raise DomainError("INTEGRITY")
            with self.connect(True) as db:
                if cancelled():
                    raise DomainError("CANCEL")
                if self._state(db, run) not in {"running", "finalizing"}:
                    raise DomainError("CONFIG")
                if (
                    db.execute(
                        "SELECT coalesce(sum(size),0) FROM artifacts WHERE id NOT IN (SELECT id FROM trash WHERE purged=1)"
                    ).fetchone()[0]
                    + len(data)
                    > self.quota
                ):
                    raise DomainError("RESOURCE")
                db.execute(
                    "INSERT INTO artifacts VALUES(?,?,?,?)",
                    (key, run, digest, len(data)),
                )
                stage.replace(target)
            return key
        finally:
            stage.unlink(missing_ok=True)

    def manifest(self, run: str) -> list[dict[str, object]]:
        with self.connect() as db:
            self._state(db, run)
            return [
                dict(r)
                for r in db.execute(
                    "SELECT * FROM artifacts WHERE run_id=? AND id NOT IN (SELECT id FROM trash) ORDER BY id",
                    (run,),
                )
            ]

    def read(self, run: str, key: str) -> bytes:
        file = self._path(run, key)
        with self.connect() as db:
            row = db.execute(
                "SELECT digest,size FROM artifacts WHERE run_id=? AND id=? AND id NOT IN (SELECT id FROM trash)",
                (run, key),
            ).fetchone()
            if row is None:
                raise DomainError("RESOURCE")
            try:
                with file.open("rb") as stream:
                    data = stream.read(row["size"] + 1)
            except OSError as exc:
                raise DomainError("INTEGRITY") from exc
            if (
                len(data) != row["size"]
                or hashlib.sha256(data).hexdigest() != row["digest"]
            ):
                raise DomainError("INTEGRITY")
            return data

    def recover(self) -> int:
        """Na inicialização exclusiva, isola resíduos sem apagar o conteúdo."""
        count = 0
        with self.connect(True) as db:
            for row in db.execute("SELECT id FROM runs"):
                run = str(row[0])
                folder = self._path(run, "0" * 32).parent
                if not folder.is_dir():
                    continue
                for file in folder.iterdir():
                    if not re.fullmatch(r"[a-f0-9]{32}(?:\.part)?", file.name):
                        continue
                    if not db.execute(
                        "SELECT 1 FROM artifacts WHERE id=? AND run_id=?",
                        (file.name, run),
                    ).fetchone():
                        file.rename(folder / (new_id() + ".orphan"))
                        count += 1
        return count

    def backup(self, destination: Path) -> None:
        destination.mkdir(mode=0o700, parents=True)
        with (
            self.connect() as db,
            closing(sqlite3.connect(destination / "catalog.sqlite")) as copy,
        ):
            db.backup(copy)
            if copy.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                raise DomainError("INTEGRITY")
            copy.execute("UPDATE trash SET purged=1")
            copy.commit()
            for run, key in copy.execute(
                "SELECT run_id,id FROM artifacts WHERE id NOT IN (SELECT id FROM trash)"
            ):
                (destination / run).mkdir(mode=0o700, exist_ok=True)
                (destination / run / key).write_bytes(self.read(run, key))
