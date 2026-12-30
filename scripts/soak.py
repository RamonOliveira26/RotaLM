"""Pressão limitada e interrupção em estado descartável. Sem pesos nem download."""

import argparse
import json
import os
import sys
from multiprocessing import get_context
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic, sleep
from typing import Any

import psutil
from rotalm.storage.catalog import Catalog
from rotalm.worker.queue import Queue, Supervisor, work
from rotalm.core.errors import DomainError

LIMITS = {
    "rss": 64 * 1024**2,
    "handles": 24,
    "threads": 4,
    "workers": 0,
    "connections": 0,
    "spool": 8 * 1024**2,
    "buffers": 16,
    "fragments": 2048,
}


def metrics(root: Path, q: Queue) -> dict[str, int]:
    proc = psutil.Process()
    handles = int(
        getattr(proc, "num_handles" if sys.platform == "win32" else "num_fds")()
    )
    try:
        connections = len(proc.net_connections())
    except (RuntimeError, psutil.AccessDenied):
        import gc
        import socket

        connections = sum(
            1
            for obj in gc.get_objects()
            if isinstance(obj, socket.socket) and obj.fileno() >= 0
        )
        connections_source = "python_sockets"
    else:
        connections_source = "os"
    return dict(
        socket_fallback=int(connections_source == "python_sockets"),
        rss=proc.memory_info().rss,
        handles=handles,
        threads=proc.num_threads(),
        workers=len(proc.children()),
        connections=connections,
        spool=sum(p.stat().st_size for p in root.rglob("*") if p.is_file()),
        buffers=len(q.buffer.data),
        fragments=sum(map(len, q.buffer.data.values())),
    )


def crash(root: Path, run: str, key: str, phase: str, signal: Any) -> None:
    db = Catalog(root)
    with db.connect() as conn:
        if phase == "migration":
            conn.executescript(
                "BEGIN IMMEDIATE; CREATE TABLE interrupted(x); PRAGMA user_version=2;"
            )
        elif phase == "read":
            conn.execute("BEGIN")
            db.read(run, key)
        else:
            from rotalm.reports.bundle import make

            blob = make(db, run)
            (root / "report.part").write_bytes(blob[: len(blob) // 2])
        signal.set()
        sleep(60)


def interrupt(root: Path, run: str, key: str, phase: str) -> None:
    ctx = get_context("spawn")
    signal = ctx.Event()
    p = ctx.Process(target=crash, args=(root, run, key, phase, signal))
    p.start()
    try:
        if not signal.wait(120):
            raise TimeoutError(phase)
    finally:
        if p.is_alive():
            p.terminate()
        p.join()
        p.close()
    db = Catalog(root)
    with db.connect() as c:
        assert c.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        assert not c.execute(
            "SELECT 1 FROM sqlite_master WHERE name='interrupted'"
        ).fetchone()
    assert db.read(run, key) and not (root / "report.zip").exists()


def sample(root: Path, cycles: int, report: dict[str, Any]) -> None:
    q = Queue(Catalog(root), 2)
    start = monotonic()
    key = active = ""
    for i in range(cycles):
        policy = "none" if i % 2 else "lru"
        active = q.submit("demo", {"policy": policy}, str(i))
        other = q.submit("demo", {}, "cancel" + str(i))
        q.private[other] = "old"
        try:
            q.submit("demo", {}, "excess")
        except DomainError as exc:
            assert exc.code == "RESOURCE"
        else:
            raise AssertionError("capacidade")
        q.cancel(other)
        assert q.state(other) == "cancelled" and not q.private
        q.buffer.begin(active)
        # Cliente abandona a observação sem consumir a conclusão.
        q.buffer.snapshot(active)
        work(root, "cpu", active)
        q.buffer.end(active)
        q.cancel(other)
        assert q.state(active) == "succeeded"
        with q.db.connect() as c:
            key = c.execute(
                "SELECT result FROM jobs WHERE run=?", (active,)
            ).fetchone()[0]
            assert not c.execute(
                "SELECT 1 FROM jobs WHERE owner IS NOT NULL"
            ).fetchone()
        result = json.loads(q.db.read(active, key))
        assert (
            result["run_id"] == active
            and result["policy"] == policy
            and not q.buffer.snapshot(other)[0]
        )
        if i < 4 or i % 4 == 3 or i == cycles - 1:
            report["series"].append(
                dict(i=i, seconds=monotonic() - start, **metrics(root, q))
            )
    for phase in ("read", "migration", "report"):
        interrupt(root, active, key, phase)
        report["recovered"].append(phase)
    q.buffer.clear()
    q = Queue(Catalog(root))
    final = q.submit("demo", {}, "restart")
    s = Supervisor(q)
    s.start()
    s.shutdown(120)
    assert q.state(final) == "succeeded" and not s.thread.is_alive()
    assert metrics(root, q)["workers"] <= report["series"][3]["workers"]
    points = report["series"][3:]
    report["delta"] = {k: max(p[k] for p in points) - points[0][k] for k in LIMITS}
    report["tail"] = {k: points[-1][k] - points[-2][k] for k in LIMITS}
    assert all(report["delta"][k] <= v for k, v in LIMITS.items())


def run(cycles: int) -> dict[str, Any]:
    if not 8 <= cycles <= 512:
        raise ValueError("Cota de 8 a 512")
    report: dict[str, Any] = dict(
        profile="offline",
        cycles=cycles,
        limits=LIMITS,
        series=[],
        recovered=[],
        failures=[],
    )
    old = os.environ.get("ROTALM_STATE")
    start = monotonic()
    try:
        with TemporaryDirectory() as folder:
            sample(Path(folder), cycles, report)
    except Exception as error:
        report["failures"].append(type(error).__name__)
    finally:
        if old is None:
            os.environ.pop("ROTALM_STATE", None)
        else:
            os.environ["ROTALM_STATE"] = old
    report["seconds"] = monotonic() - start
    return report


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("output", type=Path)
    ap.add_argument("--cycles", type=int, default=8)
    args = ap.parse_args()
    data = run(args.cycles)
    args.output.write_text(json.dumps(data, indent=2))
    print({k: v for k, v in data.items() if k != "series"})
    sys.exit(bool(data["failures"]))
