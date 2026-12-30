"""Medição de armazenamento e RSS em processos novos."""

import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import subprocess
import sys
from threading import Event, Thread, Lock
from time import perf_counter_ns
from typing import Any
import psutil
from rotalm.bench.parity import paged
from rotalm.core.errors import DomainError
from rotalm.model.backend import GenerationRequest
from rotalm.model.miniature import INPUT, tiny_granite
from rotalm.model.paged_granite import inventory, Paged
from rotalm.model.registry import state_root, REVISION
from rotalm.model.tokenize import EXAMPLES, local_tokenizer, encode
from rotalm.runtime.packing import pack
from rotalm.core.hardware import granite


class Sampler:
    def __init__(self, limit: int):
        self.process = psutil.Process()
        self.limit = limit
        self.lock = Lock()
        self.stop = Event()
        self.alert = Event()
        self.phase = "construction"
        self.peaks: dict[str, int] = {}
        self.samples = 0
        self.cost_ns = 0
        self.shared_upper: int | None = None
        self.thread = Thread(target=self.watch, daemon=True)

    def sample(self, detail: bool = False) -> None:
        start = perf_counter_ns()
        with self.lock:
            total = 0
            uss: int | None = 0 if detail else None
            for proc in [self.process, *self.process.children(recursive=True)]:
                try:
                    info = proc.memory_info()
                    total += info.rss
                    if uss is not None:
                        uss += int(proc.memory_full_info().uss)
                except (psutil.Error, AttributeError):
                    uss = None
            if uss is not None:
                self.shared_upper = max(self.shared_upper or 0, total - uss)
            self.peaks[self.phase] = max(total, self.peaks.get(self.phase, 0))
            if (
                total >= self.limit * 0.9
                or psutil.virtual_memory().available < 128 * 1024**2
            ):
                self.alert.set()
            self.samples += 1
            self.cost_ns += perf_counter_ns() - start

    def watch(self) -> None:
        while not self.stop.wait(0.025):
            self.sample()

    def check(self, *args: Any) -> None:
        if self.alert.is_set():
            raise MemoryError


def snapshot(engine: Paged) -> dict[str, int]:
    live = inventory(engine.model) if engine.model is not None else []
    if any(
        r["role"] == "common"
        and r["name"] not in engine.store.pack.common
        and not r["tied"]
        for r in live
    ):
        raise DomainError("INTEGRITY")
    entries = list(engine.pool.entries.values())
    experts = sum(len(e.buffer) for e in entries if e.buffer is not None)
    if experts != engine.pool.usage() or experts > engine.pool.limit:
        raise DomainError("INTEGRITY")
    kv = 0
    if engine.past is not None:
        kv = sum(t.untyped_storage().nbytes() for pair in engine.past for t in pair)
    return dict(
        common=sum(r["bytes"] for r in live if r["role"] == "common"),
        buffers=sum(r["bytes"] for r in live if r["role"] == "buffer"),
        experts=experts,
        kv=kv,
        read_bytes=engine.store.stats.logical_bytes,
        pool_peak=engine.pool.peak,
    )


def reject(size: int) -> bytearray:
    raise MemoryError


def measure(
    folder: Path, mini: bool, slots: int, limit: int, fault: bool
) -> dict[str, Any]:
    start = perf_counter_ns()
    probe = Sampler(limit)
    probe.thread.start()
    rows = {}
    elapsed = {}
    count = 0
    begin = start
    engine = None
    status = "pass"
    try:
        probe.sample()
        probe.check()
        engine = paged(folder, mini, slots, slots == (4 if mini else 32))
        if fault:
            engine.pool.allocate = reject
        tokens = (
            INPUT if mini else encode(local_tokenizer(), EXAMPLES["email-pt"]).tokens
        )
        probe.check()
        engine.open()
        engine.torch.set_num_threads(1)
        for layer in engine.model.model.layers:
            layer.register_forward_pre_hook(probe.check)
        for phase in ("construction", "prefill", "decode", "close"):
            probe.phase = phase
            probe.check()
            if phase == "prefill":
                count += int(
                    engine.prefill(GenerationRequest(tokens, 3)).token is not None
                )
            elif phase == "decode":
                count += int(engine.step().token is not None)
            elif phase == "close":
                engine.close()
            rows[phase] = snapshot(engine)
            probe.sample(True)
            end = perf_counter_ns()
            elapsed[phase] = end - begin
            begin = end
            probe.check()
    except MemoryError:
        status = "limit" if probe.alert.is_set() else "allocation_failed"
    finally:
        if engine:
            engine.close()
        probe.stop.set()
        probe.thread.join()
    return dict(
        status=status,
        pid=os.getpid(),
        slots=slots,
        tokens=count,
        capacity=engine.pool.limit if engine else None,
        peak_rss=max(probe.peaks.values()),
        rss=probe.peaks,
        steps=rows,
        durations_ns=elapsed,
        shared_upper=probe.shared_upper,
        samples=probe.samples,
        sample_ns=probe.cost_ns,
        sampling_fraction=probe.cost_ns / (perf_counter_ns() - start),
        released=engine is None or not engine.pool.usage(),
    )


def launch(
    work: Path, mode: str, mini: bool, limit: int, fault: bool = False
) -> dict[str, Any]:
    subprocess.run(
        [
            sys.executable,
            "-m",
            "rotalm.bench.memory",
            "--worker",
            str(work),
            mode,
            str(int(mini)),
            str(limit),
            str(int(fault)),
        ],
        check=True,
        timeout=1800,
    )
    if mode == "prepare":
        return {}
    return dict(json.loads((work / "result.json").read_text()))


def run(
    mini: bool = True, limit: int = 2 * 1024**3, fault: bool = False
) -> list[dict[str, Any]]:
    if limit < 1:
        raise ValueError("Limite inválido")
    with TemporaryDirectory() as tmp:
        work = Path(tmp)
        results = []
        for slots in (1, 2, 4) if mini else (1, 8, 16, 32):
            needed = (
                slots * 4608
                if mini
                else granite()["total"]
                - granite()["experts"]
                + 24 * (slots * 3 * 512 * 1024 * 4 + 512 * 1024 * 2)
            )
            if needed > min(limit * 0.9, psutil.virtual_memory().available):
                results.append(dict(status="blocked_external", slots=slots))
                continue
            if not (work / "pack").exists():
                launch(work, "prepare", mini, limit)
            results.append(launch(work, str(slots), mini, limit))
        if fault and (work / "pack").exists():
            results.append(launch(work, "1", mini, limit, True))
        return results


if __name__ == "__main__":
    if sys.argv[1:2] == ["--worker"]:
        folder = Path(sys.argv[2])
        mode = sys.argv[3]
        mini = bool(int(sys.argv[4]))
        if mode == "prepare":
            source = folder / "tiny" if mini else state_root() / REVISION
            if mini:
                tiny_granite().save_pretrained(source, safe_serialization=True)
            pack(source, folder / "pack", "tiny" if mini else REVISION, copy=mini)
        else:
            data = measure(
                folder, mini, int(mode), int(sys.argv[5]), bool(int(sys.argv[6]))
            )
            (folder / "result.json").write_text(json.dumps(data))
    else:
        print(
            json.dumps(
                run(
                    "--real" not in sys.argv,
                    limit=8 * 1024**3 if "--real" in sys.argv else 2 * 1024**3,
                )
            )
        )
