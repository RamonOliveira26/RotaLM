"""Execução serial isolada. Apenas unidades completas sobrevivem à retomada."""

import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
from time import perf_counter_ns as now
from collections.abc import Callable
from typing import Any
import psutil
from rotalm.bench.protocol import Study, read
from rotalm.model.registry import state_root
from rotalm.core.identity import new_id, canonical, fingerprint, derive

Row = dict[str, Any]


def persist(path: Path, row: Row) -> None:
    pending = path.with_suffix(".pending")
    with pending.open("xb") as out:
        out.write(canonical(dict(data=row, sha256=fingerprint(row))))
        out.flush()
        os.fsync(out.fileno())
    pending.replace(path)


def results(folder: Path, study: Study) -> list[Row]:
    study.freeze(folder / "plan.json")
    rows = []
    for path in sorted(folder.glob("attempt-*.json")):
        envelope = json.loads(path.read_bytes())
        row = envelope["data"]
        if (
            envelope["sha256"] != fingerprint(row)
            or row["study"] != study.digest
            or path.stem != "attempt-" + row["id"]
        ):
            raise ValueError("Registro divergente")
        rows.append(row)
    return sorted(rows, key=lambda r: r["sequence"])


def environment(study: Study, seed: int) -> dict[str, str]:
    keys = (
        "PATH",
        "SYSTEMROOT",
        "WINDIR",
        "TEMP",
        "TMP",
        "USERPROFILE",
        "HOME",
        "ROTALM_STATE",
        "LOCALAPPDATA",
    )
    env = {k: os.environ[k] for k in keys if k in os.environ}
    for key in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS"):
        env[key] = str(study.threads)
    env.update(
        HF_HUB_OFFLINE="1",
        HF_HUB_DISABLE_TELEMETRY="1",
        TOKENIZERS_PARALLELISM="false",
        PYTHONHASHSEED=str(seed % 2**32),
        PYTHONUTF8="1",
    )
    return env


def terminate(p: subprocess.Popen[bytes]) -> None:
    try:
        for child in reversed(psutil.Process(p.pid).children(recursive=True)):
            try:
                child.kill()
            except psutil.NoSuchProcess:
                pass
    except psutil.NoSuchProcess:
        pass
    p.kill()


def unit(
    folder: Path,
    study: Study,
    pair: Row,
    arm: str,
    cancel: Callable[[], bool],
    started: Callable[[subprocess.Popen[bytes]], None] | None,
    sequence: int,
    remaining_ns: int,
) -> Row:
    identifier = new_id()
    seed = derive(study.settings.seed, str(pair["id"])) % 2**32
    row: Row = dict(
        id=identifier,
        study=study.digest,
        pair=pair,
        arm=arm,
        seed=seed,
        sequence=sequence,
    )
    start = now()
    status = "failed"
    with subprocess.Popen(
        [
            sys.executable,
            "-m",
            "rotalm.bench.unit",
            str(folder),
            str(pair["id"]),
            arm,
            str(seed),
        ],
        env=environment(study, seed),
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
    ) as p:
        row["pid"] = p.pid
        try:
            if started:
                started(p)
            while True:
                if cancel():
                    status = "cancelled"
                elif now() - start > min(remaining_ns, study.timeout_s * 10**9):
                    status = "timeout"
                elif shutil.disk_usage(folder).free < 4096:
                    status = "disk"
                else:
                    try:
                        proc = psutil.Process(p.pid)
                        if (
                            proc.memory_info().rss
                            + sum(child.memory_info().rss for child in proc.children())
                            > study.memory_limit_bytes
                        ):
                            status = "memory"
                    except psutil.Error:
                        pass
                if status != "failed":
                    terminate(p)
                    p.communicate()
                    break
                try:
                    stdout, _ = p.communicate(timeout=0.25)
                except subprocess.TimeoutExpired:
                    continue
                if p.returncode == 0:
                    payload = json.loads(stdout)
                    if payload["arm"] != arm or payload["case"] != pair["case"]:
                        raise ValueError("Unidade incompatível")
                    row["observation"] = payload
                    status = "degraded" if payload.get("degraded") else "pass"
                break
        finally:
            if p.poll() is None:
                terminate(p)
                p.communicate()
    row.update(status=status, elapsed_ns=now() - start)
    return row


def run(
    study: Study,
    folder: Path,
    *,
    cancel: Callable[[], bool] = lambda: False,
    started: Callable[[subprocess.Popen[bytes]], None] | None = None,
) -> Row:
    folder.mkdir(parents=True, exist_ok=True)
    study.freeze(folder / "plan.json")
    rows = results(folder, study)
    done = {(r["pair"]["id"], r["arm"]) for r in rows if r["status"] == "pass"}
    if len(done) != sum(r["status"] == "pass" for r in rows):
        raise ValueError("Observação duplicada")
    blocked = study.blockers()
    if blocked:
        return dict(status="blocked_external", reason=blocked)
    spent = sum(r["elapsed_ns"] for r in rows)
    for pair in study.pairs():
        for arm in pair["order"]:
            if (pair["id"], arm) in done:
                continue
            remaining = study.duration_limit_s * 10**9 - spent
            if cancel():
                return dict(status="cancelled", valid=len(done))
            used = sum(p.stat().st_size for p in folder.iterdir() if p.is_file())
            if remaining <= 0 or used + 4096 > study.disk_limit_bytes:
                return dict(status="budget", valid=len(done))
            row = unit(folder, study, pair, arm, cancel, started, len(rows), remaining)
            if len(canonical(row)) + used + 150 > study.disk_limit_bytes:
                row.pop("observation", None)
                row["status"] = "disk"
            persist(folder / f"attempt-{row['id']}.json", row)
            rows.append(row)
            spent += row["elapsed_ns"]
            if row["status"] != "pass":
                return dict(status=row["status"], valid=len(done), attempt=row["id"])
            done.add((pair["id"], arm))
        persist(
            folder / "checkpoint.json",
            dict(study=study.digest, last_pair=pair["id"], valid=len(done)),
        )
    return dict(
        status="complete",
        valid=len(done),
        attempts=len(rows),
        failures=len(rows) - len(done),
    )


def command(path: Path, resume: str | None) -> int:
    try:
        study = read(path)
        identifier = resume or new_id()
        if not re.fullmatch("[0-9a-f]{32}", identifier):
            raise ValueError
        folder = state_root().parent / "campaigns" / identifier
        if resume and not (folder / "plan.json").exists():
            raise ValueError
        print(json.dumps(dict(campaign=identifier, sha256=study.digest)), flush=True)
        report = run(study, folder)
        print(json.dumps(report))
        return 0 if report["status"] == "complete" else 3
    except KeyboardInterrupt:
        return 130
    except (OSError, ValueError, TypeError, KeyError):
        print("Campanha inválida. Confira a configuração e o manifesto.")
        return 2
