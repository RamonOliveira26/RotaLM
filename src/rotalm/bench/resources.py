"""Amostragem fora do laço do modelo. Um canal energético por ensaio."""

from collections.abc import Callable
from dataclasses import dataclass
from importlib import import_module
from math import isfinite
from threading import Thread, Event
from time import perf_counter_ns as now
from typing import Any, Literal, Self
import psutil
from rotalm.runtime.pool import Pool


@dataclass(frozen=True)
class Sensor:
    read: Callable[[], float]
    scope: str
    unit: Literal["W", "J"]
    resolution: float
    uncertainty: float | None


def energy(
    sensor: Sensor, samples: list[tuple[int, float | None]], max_gap_ns: int
) -> dict[str, Any]:
    if (
        sensor.unit not in ("J", "W")
        or not sensor.scope
        or sensor.resolution <= 0
        or max_gap_ns <= 0
    ):
        raise ValueError("Sensor inválido")
    value = 0.0
    gaps = resets = 0
    for (a, x), (b, y) in zip(samples, samples[1:]):
        if b <= a:
            raise ValueError("Tempo inválido")
        if (
            b - a > max_gap_ns
            or x is None
            or y is None
            or min(x, y) < 0
            or not isfinite(x)
            or not isfinite(y)
        ):
            gaps += 1
        elif sensor.unit == "W":
            value += (x + y) * 0.5 * (b - a) / 1e9
        elif y < x:
            resets += 1
        else:
            value += y - x
    return dict(
        joules=value if len(samples) > 1 and not gaps + resets else None,
        gaps=gaps,
        resets=resets,
        scope=sensor.scope,
        unit=sensor.unit,
        resolution=sensor.resolution,
        uncertainty=sensor.uncertainty,
    )


class Monitor:
    def __init__(
        self,
        hz: float = 10,
        *,
        pool: Pool | None = None,
        sensor: Sensor | None = None,
        cuda: str | None = None,
    ):
        if not 0 < hz <= 1000:
            raise ValueError("Frequência inválida")
        self.hz = hz
        self.pool = pool
        self.cuda = cuda
        self.sensor = sensor
        self.stop = Event()
        self.thread = Thread(target=self.watch, daemon=True)
        self.process = psutil.Process()
        self.samples: list[tuple[int, float | None]] = []
        self.io: list[tuple[int, int]] = []
        self.errors: set[str] = set()
        self.peaks: dict[str, int] = {}
        self.minimum: int | None = None
        self.cost_ns = 0

    def sample(self) -> None:
        start = now()

        def peak(key: str, value: int) -> None:
            self.peaks[key] = max(value, self.peaks.get(key, 0))

        try:
            peak("rss_bytes", self.process.memory_info().rss)
            available = psutil.virtual_memory().available
            self.minimum = (
                available if self.minimum is None else min(available, self.minimum)
            )
            counters = self.process.io_counters()
            self.io.append((counters.read_bytes, counters.write_bytes))
        except (psutil.Error, OSError, AttributeError, NotImplementedError):
            self.errors.add("process")
        if self.pool:
            peak("pool_bytes", self.pool.peak)
            peak("pool_sampled_bytes", self.pool.usage())
        if self.cuda:
            try:
                api = import_module("torch").cuda
                free, total = api.mem_get_info(self.cuda)
                peak("global_used_bytes", total - free)
                peak("allocated_bytes", api.max_memory_allocated(self.cuda))
                peak("reserved_bytes", api.max_memory_reserved(self.cuda))
            except (ImportError, AssertionError, OSError, RuntimeError):
                self.errors.add("cuda")
        reading = None
        if self.sensor:
            try:
                reading = float(self.sensor.read())
            except (ValueError, TypeError, OSError, RuntimeError):
                self.errors.add("energy")
        self.samples.append((now(), reading))
        self.cost_ns += now() - start

    def watch(self) -> None:
        while not self.stop.wait(1 / self.hz):
            self.sample()

    def __enter__(self) -> Self:
        self.sample()
        self.thread.start()
        return self

    def __exit__(self, *args: object) -> None:
        self.stop.set()
        self.thread.join()
        self.sample()

    def report(self) -> dict[str, Any]:
        duration = self.samples[-1][0] - self.samples[0][0]
        io = None
        if len(self.io) >= 2 and "process" not in self.errors:
            io = dict(
                read_bytes=self.io[-1][0] - self.io[0][0],
                write_bytes=self.io[-1][1] - self.io[0][1],
            )
        return dict(
            target_hz=self.hz,
            observed_hz=(len(self.samples) - 1) * 1e9 / duration if duration else None,
            samples=len(self.samples),
            peaks=self.peaks,
            available_min_bytes=self.minimum,
            io=io,
            sampling_ns=self.cost_ns,
            errors=sorted(self.errors),
            energy=energy(self.sensor, self.samples, int(3e9 / self.hz))
            if self.sensor
            else dict(joules=None, reason="sem sensor"),
        )


def interference(
    baseline_ns: int, observed_ns: int, threshold: float = 0.05
) -> dict[str, Any]:
    if min(baseline_ns, observed_ns) <= 0 or not isfinite(threshold) or threshold < 0:
        raise ValueError("Tempo ou limite inválido")
    change = observed_ns / baseline_ns - 1
    return dict(change=change, excessive=change > threshold)
