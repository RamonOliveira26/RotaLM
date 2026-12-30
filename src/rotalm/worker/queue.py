"""Fila local SQLite. Uma posse por dispositivo e publicação após conclusão."""

import json
from dataclasses import dataclass
from multiprocessing import get_context
import os
from pathlib import Path
import sqlite3
from threading import Thread, Event, Lock
from time import time_ns, monotonic
from typing import Any
from rotalm.worker.stream import Buffer, Producer
import psutil
from rotalm.core.errors import DomainError
from rotalm.core.identity import new_id, fingerprint, canonical, Clock
from rotalm.storage.catalog import Catalog, NEXT

SCHEMA = """
CREATE TABLE IF NOT EXISTS jobs(
 run TEXT PRIMARY KEY REFERENCES runs, op TEXT NOT NULL, idem TEXT NOT NULL, digest TEXT NOT NULL,
 body BLOB NOT NULL, priority INTEGER NOT NULL, device TEXT NOT NULL,
 owner TEXT, pulse INTEGER, pid INTEGER, start REAL, result TEXT REFERENCES artifacts,
 UNIQUE(op,idem));
CREATE UNIQUE INDEX IF NOT EXISTS device_owner ON jobs(device) WHERE owner IS NOT NULL;
"""


@dataclass(frozen=True)
class Job:
    run: str
    op: str
    body: dict[str, Any]
    owner: str


class Queue:
    def __init__(self, catalog: Catalog, limit: int = 32):
        self.db = catalog
        self.limit = limit
        self.closed = False
        self.private: dict[str, str] = {}
        self.lock = Lock()
        self.buffer = Buffer()
        with catalog.connect() as con:
            con.executescript(SCHEMA)

    def submit(
        self,
        op: str,
        body: dict[str, Any],
        idem: str,
        device: str = "cpu",
        *,
        digest: str | None = None,
        previous: str | None = None,
        config: str | None = None,
    ) -> str:
        if (
            self.closed
            or device not in ("cpu", "cuda:0")
            or not 1 <= len(idem) <= 128
            or op not in ("demo", "replay", "generate", "trace", "campaign", "prepare")
            or len(canonical(body)) > 65536
            or "text" in body
        ):
            raise DomainError("CONFIG")
        identity = fingerprint([body, device, digest, previous, config])
        with self.db.connect(True) as c:
            existing = c.execute(
                "SELECT run,digest FROM jobs WHERE op=? AND idem=?", (op, idem)
            ).fetchone()
            if existing:
                if existing[1] != identity:
                    raise DomainError("INTEGRITY")
                return str(existing[0])
            if (
                c.execute(
                    "SELECT COUNT(*) FROM jobs JOIN runs ON jobs.run=runs.id WHERE state='queued'"
                ).fetchone()[0]
                >= self.limit
            ):
                raise DomainError("RESOURCE")
            run = new_id()
            stamp = Clock().stamp()["utc"]
            c.execute(
                "INSERT INTO runs(id,state,created) VALUES(?,'queued',?)", (run, stamp)
            )
            if previous and self.db._state(c, previous) in NEXT:
                raise DomainError("CONFIG")
            c.execute("INSERT INTO attempts VALUES(?,?)", (run, previous))
            if config:
                if not c.execute(
                    "SELECT 1 FROM configs WHERE id=?", (config,)
                ).fetchone():
                    raise DomainError("RESOURCE")
                c.execute("INSERT INTO config_usage VALUES(?,?)", (run, config))
            c.execute(
                "INSERT INTO events(run_id,utc,state) VALUES(?,?,'queued')",
                (run, stamp),
            )
            c.execute(
                "INSERT INTO jobs(run,op,idem,digest,body,priority,device) VALUES(?,?,?,?,?,?,?)",
                (
                    run,
                    op,
                    idem,
                    identity,
                    canonical(body),
                    int(op == "campaign"),
                    device,
                ),
            )
            return run

    def _change(
        self, c: sqlite3.Connection, run: str, target: str, reason: str | None = None
    ) -> None:
        current = self.db._state(c, run)
        if (
            target not in NEXT.get(current, set())
            or not c.execute(
                "UPDATE runs SET state=? WHERE id=? AND state=?", (target, run, current)
            ).rowcount
        ):
            raise DomainError("CONFIG")
        c.execute(
            "INSERT INTO events(run_id,utc,state,reason) VALUES(?,?,?,?)",
            (run, Clock().stamp()["utc"], target, reason),
        )

    def claim(self, device: str = "cpu", expected: str | None = None) -> Job | None:
        with self.db.connect(True) as c:
            if c.execute(
                "SELECT run FROM jobs WHERE owner IS NOT NULL AND device=?", (device,)
            ).fetchone():
                return None
            row = c.execute(
                "SELECT run,op,body FROM jobs JOIN runs ON run=id WHERE state='queued' AND device=? AND (? IS NULL OR run=?) ORDER BY priority,jobs.rowid LIMIT 1",
                (device, expected, expected),
            ).fetchone()
            if not row:
                return None
            job = Job(row[0], row[1], json.loads(row[2]), new_id())
            self._change(c, job.run, "preparing")
            c.execute(
                "UPDATE jobs SET owner=?, pulse=?,pid=?,start=? WHERE run=?",
                (
                    job.owner,
                    time_ns(),
                    os.getpid(),
                    psutil.Process().create_time(),
                    job.run,
                ),
            )
            return job

    def pulse(self, job: Job) -> bool:
        with self.db.connect(True) as c:
            return bool(
                c.execute(
                    "UPDATE jobs SET pulse=? WHERE run=? AND owner=?",
                    (time_ns(), job.run, job.owner),
                ).rowcount
            )

    def cancel(self, run: str) -> None:
        with self.db.connect(True) as c:
            state = self.db._state(c, run)
            if state in NEXT and state != "cancel_requested":
                self._change(c, run, "cancel_requested", "user")
                if state == "queued":
                    self._change(c, run, "cancelled")

        with self.lock:
            self.private.pop(run, None)

    def state(self, run: str) -> str:
        with self.db.connect() as c:
            return self.db._state(c, run)

    def finish(self, job: Job, outcome: str, result: str | None = None) -> None:
        with self.db.connect(True) as c:
            if not c.execute(
                "SELECT 1 FROM jobs WHERE run=? AND owner=?", (job.run, job.owner)
            ).fetchone():
                raise DomainError("CONFIG")
            state = self.db._state(c, job.run)
            if state == "cancel_requested":
                outcome = "cancelled"
            if outcome == "succeeded" and (
                not result
                or not c.execute(
                    "SELECT id FROM artifacts WHERE id=? AND run_id=?",
                    (result, job.run),
                ).fetchone()
            ):
                raise DomainError("INTEGRITY")
            if outcome not in (
                "succeeded",
                "cancelled",
                "failed",
                "blocked",
                "interrupted",
            ):
                raise DomainError("CONFIG")
            self._change(
                c,
                job.run,
                outcome,
                None if outcome in ("succeeded", "cancelled") else "internal",
            )
            c.execute(
                "UPDATE jobs SET owner=NULL,result=? WHERE run=?",
                (result if outcome == "succeeded" else None, job.run),
            )

    def recover(self, age_s: float = 30) -> int:
        count = 0
        with self.db.connect(True) as c:
            for r in c.execute(
                "SELECT * FROM jobs WHERE owner IS NOT NULL AND pulse<=?",
                (time_ns() - int(age_s * 1e9),),
            ).fetchall():
                try:
                    if psutil.Process(r["pid"]).create_time() == r["start"]:
                        continue
                except psutil.NoSuchProcess:
                    pass
                except psutil.AccessDenied:
                    continue
                if self.db._state(c, r["run"]) in NEXT:
                    self._change(
                        c,
                        r["run"],
                        "cancelled"
                        if self.db._state(c, r["run"]) == "cancel_requested"
                        else "interrupted",
                        "shutdown",
                    )
                c.execute("UPDATE jobs SET owner=NULL WHERE run=?", (r["run"],))
                count += 1
        return count


def execute(
    queue: Queue, job: Job, prompt: str | None = None, producer: Producer | None = None
) -> dict[str, Any]:
    from rotalm.core.services import Services, Local
    from rotalm.config.schema import Settings
    from rotalm.bench.protocol import Study

    services = Services(queue.db, Local(True))

    def cancel() -> bool:
        return queue.state(job.run) == "cancel_requested"

    if job.op in ("generate", "trace"):
        from rotalm.core.generation import Generate, generate
        from rotalm.model.tokenize import EXAMPLES

        args = Generate(
            **job.body, text=prompt or EXAMPLES.get(job.body.get("example", ""))
        )
        return generate(
            args,
            queue.db,
            job.run,
            lambda s: None,
            managed=True,
            cancelled=cancel,
            produced=producer,
        )
    if job.op == "replay":
        from rotalm.core.simulation import pilot

        cfg = Settings.model_validate(job.body)
        return dict(
            source=cfg.source,
            mode=cfg.mode,
            policy=cfg.policy,
            capacity=cfg.capacity,
            **pilot(queue.db, job.run, cfg, True),
        )
    if job.op == "demo":
        return dict(
            source="synthetic",
            mode="simulation",
            policy=job.body.get("policy", "lru"),
            capacity=job.body.get("capacity", 2),
            **services.simulate(Settings.model_validate(job.body)),
        )
    if job.op == "campaign":
        from rotalm.bench.runner import run

        study = Study.model_validate(job.body["study"])
        cid = job.body.get("resume", job.run)
        report = run(study, queue.db.root / "campaigns" / cid, cancel=cancel)
        if report["status"] != "complete":
            raise DomainError("RESOURCE")
        return dict(
            campaign=cid,
            sha256=study.digest,
            source=study.settings.source,
            mode=study.settings.mode,
            **report,
        )
    if job.op == "prepare":
        if job.body.get("resource") == "sage-e1":
            from rotalm.data import e1

            e1.prepare(target=queue.db.root / "datasets" / e1.REV / e1.NAME)
            return {"revision": e1.REV, "bytes": e1.SIZE}
        return services.prepare_model()
    raise DomainError("CONFIG")


def work(
    root: Path,
    device: str,
    expected: str | None = None,
    prompt: str | None = None,
    channel: Any = None,
) -> None:
    os.environ["ROTALM_STATE"] = str(root)
    queue = Queue(Catalog(root))
    job = queue.claim(device, expected)
    if not job:
        return
    stop = Event()

    def beat() -> None:
        while not stop.wait(2):
            if not queue.pulse(job):
                return

    thread = Thread(target=beat, daemon=True)
    thread.start()
    try:
        queue.db.transition(job.run, "running")
        payload = execute(
            queue, job, prompt, Producer(channel) if channel is not None else None
        )
        queue.db.transition(job.run, "finalizing")
        artifact = queue.db.publish(
            job.run,
            canonical(
                dict(payload, run_id=job.run, status="succeeded", schema_version=1)
            ),
        )
        queue.finish(job, "succeeded", artifact)
    except Exception:
        queue.finish(job, "failed")
    finally:
        stop.set()
        thread.join()


class Supervisor:
    def __init__(self, queue: Queue, device: str = "cpu"):
        self.queue = queue
        self.device = device
        self.stop = Event()
        self.thread = Thread(target=self._loop, daemon=True)

    def _loop(self) -> None:
        while not self.stop.is_set():
            self.queue.recover()
            with self.queue.db.connect() as c:
                pending = c.execute(
                    "SELECT run FROM jobs JOIN runs ON run=id WHERE state='queued' AND device=? AND NOT EXISTS(SELECT 1 FROM jobs WHERE device=? AND owner IS NOT NULL) ORDER BY priority,jobs.rowid LIMIT 1",
                    (self.device, self.device),
                ).fetchone()
            if not pending:
                self.stop.wait(0.25)
                continue
            run = pending[0]
            with self.queue.lock:
                prompt = self.queue.private.pop(run, None)
            channel = get_context("spawn").Queue(64)
            self.queue.buffer.begin(run)
            p = get_context("spawn").Process(
                target=work,
                args=(self.queue.db.root, self.device, run, prompt, channel),
            )
            p.start()
            del prompt
            deadline = None
            while p.is_alive() and not self.stop.wait(0.05):
                self.queue.buffer.drain(run, channel)
                if self.queue.state(run) == "cancel_requested":
                    deadline = deadline or monotonic() + 3
                    if monotonic() > deadline:
                        break
            forced = p.is_alive()
            if forced:
                try:
                    for child in reversed(
                        psutil.Process(p.pid).children(recursive=True)
                    ):
                        child.terminate()
                except psutil.NoSuchProcess:
                    pass
                p.terminate()
            p.join()
            p.close()
            if not forced:
                self.queue.buffer.drain(run, channel)
            channel.close()
            self.queue.buffer.end(run)
            with self.queue.lock:
                self.queue.private.pop(run, None)
            self.queue.recover(0)

    def start(self) -> None:
        self.thread.start()

    def shutdown(self, timeout: float = 10) -> None:
        self.queue.closed = True
        end = monotonic() + timeout
        while monotonic() < end and self.thread.is_alive():
            with self.queue.db.connect() as c:
                if not c.execute(
                    "SELECT 1 FROM jobs JOIN runs ON run=id WHERE device=? AND (state='queued' OR owner IS NOT NULL)",
                    (self.device,),
                ).fetchone():
                    break
            self.stop.wait(0.05)
        self.stop.set()
        if self.thread.is_alive():
            self.thread.join()
