"""Calibração local, sem inferir ganhos a partir de acertos."""

from collections.abc import Callable
from importlib import import_module
from statistics import median
import platform
from time import get_clock_info, perf_counter_ns
from typing import Any
from rotalm.core.identity import fingerprint
from rotalm.policy.planner import Planner, Cost
from rotalm.policy.predict import Forecast
from rotalm.runtime.dispatch_cpu import Dispatcher
from rotalm.runtime.packing import Pack
from rotalm.runtime.pool import Pool
from rotalm.runtime.weight_store import WeightStore


def sample(
    action: Callable[[], Any],
    validate: Callable[[Any], bool],
    *,
    clock: Callable[[], int] = perf_counter_ns,
    resolution: float = get_clock_info("perf_counter").resolution * 1e9,
    n: int = 7,
) -> dict[str, Any]:
    if n < 3 or resolution <= 0:
        raise ValueError("Amostra insuficiente")
    values = []
    for i in range(n + 2):
        start = clock()
        result = action()
        took = clock() - start
        if took < 0 or not validate(result):
            raise ValueError("Medição inválida")
        if i >= 2:
            values.append(took)
    center = median(values)
    return dict(
        median_ns=center,
        mad_ns=median(abs(v - center) for v in values),
        n=n,
        warmups=2,
        resolution_ns=resolution,
        valid=min(values) >= resolution * 5,
    )


def environment(pack: Pack, device: str = "cpu") -> dict[str, Any]:
    torch = import_module("torch")
    return dict(
        device=device,
        hardware=torch.cuda.get_device_name(device)
        if device.startswith("cuda")
        else platform.processor(),
        system=platform.system(),
        threads=torch.get_num_threads(),
        precision="fp32",
        backend=str(torch.__version__),
        source=fingerprint(str(pack.file.resolve())),
        layout=pack.identity,
    )


def calibrate(pack: Pack, device: str = "cpu") -> dict[str, Any]:
    torch = import_module("torch")
    env = environment(pack, device)
    classes = {}
    with WeightStore(pack) as store, torch.inference_mode():
        d = Dispatcher(store, Pool(1, 1))
        for layer, j in d.blocks:
            key, size, scratch = d.spec(layer, j)
            if str(size) in classes:
                continue
            shape = d.blocks[layer, j]["gate"].shape
            dst = memoryview(bytearray(size))
            stage = memoryview(bytearray(scratch))
            host = bytearray(size)
            d.loader(key, dst, stage)
            host[:] = dst
            x = torch.linspace(-1, 1, shape[1]).reshape(1, -1)
            expected = d.project(key, dst, x)
            if not torch.isfinite(expected).all() or not expected.abs().sum():
                raise ValueError("Projeção degenerada")

            def read() -> int:
                before = store.stats.logical_bytes
                d.loader(key, dst, stage)
                return store.stats.logical_bytes - before

            def copy() -> None:
                host[:] = dst

            count = sum(a == layer for a, _ in d.blocks)
            forecast = Forecast(
                layer, "decode", 1, 0, (1.0,) + (0.0,) * (count - 1), (), 0
            )
            planner = Planner(1, size, 1)
            costs = {i: Cost(size, 1, 1, 1) for i in range(count)}
            disk = sum(b.size for b in d.blocks[layer, j].values())
            tests = dict(
                read=sample(read, lambda value: value == disk and host == dst),
                host=sample(copy, lambda _: host == dst),
                expert=sample(
                    lambda: d.project(key, dst, x),
                    lambda result: torch.equal(result, expected),
                ),
                decision=sample(
                    lambda: planner.plan(
                        forecast, costs, available=size, deadline_ms=10
                    ),
                    lambda p: len(p.copies) == 1 and p.copies[0].expert == 0,
                ),
            )
            if device.startswith("cuda"):
                source = torch.frombuffer(host, dtype=torch.float32).pin_memory()
                target = torch.empty_like(source, device=device)
                event = torch.cuda.Event()

                def transfer() -> None:
                    target.copy_(source, non_blocking=True)
                    event.record(torch.cuda.current_stream(device))
                    event.synchronize()

                tests["h2d"] = sample(
                    transfer, lambda _: torch.equal(target.cpu(), source)
                )
                tx = x.to(device)
                inner, width = shape

                def compute() -> Any:
                    gate, up = torch.nn.functional.linear(
                        tx, target[: 2 * inner * width].view(2 * inner, width)
                    ).chunk(2, -1)
                    y = torch.nn.functional.linear(
                        torch.nn.functional.silu(gate) * up,
                        target[2 * inner * width :].view(width, inner),
                    )
                    event.record(torch.cuda.current_stream(device))
                    event.synchronize()
                    return y

                tests["expert"] = sample(
                    compute,
                    lambda y: torch.allclose(y.cpu(), expected, rtol=1e-4, atol=1e-5),
                )
            classes[str(size)] = dict(
                tests=tests,
                disk_bytes=disk,
                valid=all(t["valid"] for t in tests.values()),
            )
    return dict(environment=env, classes=classes)


def estimate(
    table: dict[str, Any] | None, env: dict[str, Any], size: int, horizon: int
) -> tuple[Cost | None, str]:
    if not table:
        return None, "ausente"
    if table.get("environment") != env:
        return None, "ambiente incompatível"
    row = table.get("classes", {}).get(str(size))
    if not row or not row.get("valid") or horizon < 1:
        return None, "sem calibração válida"
    metrics = row["tests"]
    movement = metrics["read"]["median_ns"] + metrics.get("h2d", {}).get("median_ns", 0)
    overlap = min(movement, horizon * metrics["expert"]["median_ns"])
    return Cost(
        size,
        movement / 1e6,
        overlap / 1e6,
        movement / 1e6,
        decision_ms=metrics["decision"]["median_ns"] / 1e6,
    ), "estimativa"
