"""CUDA opcional FP32 com slots globais e origem verificada no host."""

from dataclasses import dataclass
from importlib import import_module
from time import perf_counter_ns as now
from types import MethodType
from typing import Any
import psutil
from rotalm.core.errors import DomainError
from rotalm.model.paged_granite import Paged, inventory
from rotalm.runtime.dispatch_cpu import Dispatcher
from rotalm.runtime.device_events import Timeline
from rotalm.runtime.pool import Key


@dataclass
class Slot:
    host: Any
    device: Any
    key: Key | None = None
    ready: Any = None
    used: Any = None

    def overwrite(self, copy: Any) -> None:
        if self.ready is not None and not self.ready.query():
            self.ready.synchronize()
        if self.used is not None:
            copy.wait_event(self.used)
        self.key = None

    def consume(self, stream: Any) -> None:
        if self.ready is None or self.key is None:
            raise DomainError("INTEGRITY")
        stream.wait_event(self.ready)


class Accelerator:
    def __init__(
        self,
        d: Dispatcher,
        count: int,
        host_limit: int,
        device_limit: int,
        device: str = "cuda:0",
    ):
        torch = self.torch = import_module("torch")
        if not torch.cuda.is_available():
            raise DomainError("RESOURCE")
        if not device.startswith("cuda:") or count < 1:
            raise DomainError("CONFIG")
        self.d = d
        self.device = device
        sizes = {d.spec(*pair)[1:] for pair in d.blocks}
        if len(sizes) != 1:
            raise DomainError("ADAPTER")
        self.size, stage = sizes.pop()
        self.device_bytes = count * self.size
        self.host_bytes = self.device_bytes + stage
        if self.host_bytes > min(
            host_limit, psutil.virtual_memory().available
        ) or self.device_bytes > min(device_limit, torch.cuda.mem_get_info(device)[0]):
            raise DomainError("RESOURCE")
        self.scratch = memoryview(bytearray(stage))
        self.copy = torch.cuda.Stream(device=device)
        self.slots = [
            Slot(
                torch.empty(self.size // 4, dtype=torch.float32, pin_memory=True),
                torch.empty(self.size // 4, dtype=torch.float32, device=device),
            )
            for _ in range(count)
        ]
        self.h2d = 0
        self.count_bytes = 0
        self.router_ns = 0
        self.decision_ns = 0
        self.hits = 0
        self.timeline: Timeline | None = None

    def measure(self) -> None:
        if self.timeline:
            raise DomainError("CONFIG")
        self.timeline = Timeline(self.torch, self.device, self.copy)

    def report(self) -> dict[str, dict[str, int]]:
        if not self.timeline:
            raise DomainError("CONFIG")
        timing = self.timeline.finish()
        self.timeline = None
        return timing

    def fetch(self, layer: int, j: int) -> Slot:
        begin = now()
        key, size, _ = self.d.spec(layer, j)
        choice = next((i for i, s in enumerate(self.slots) if s.key == key), 0)
        slot = self.slots.pop(choice)
        self.slots.append(slot)
        self.decision_ns += now() - begin
        if slot.key != key:
            slot.overwrite(self.copy)
            self.d.loader(key, memoryview(slot.host.numpy()).cast("B"), self.scratch)
            with self.torch.cuda.stream(self.copy):
                if self.timeline:
                    copy_start = self.timeline.mark(self.copy)
                slot.device.copy_(slot.host, non_blocking=True)
                if self.timeline:
                    slot.ready = self.timeline.end("copy", copy_start, self.copy)
                else:
                    slot.ready = self.torch.cuda.Event()
                    slot.ready.record(self.copy)
                slot.key = key
                slot.used = None
                self.h2d += size
        elif slot.ready.query():
            self.hits += 1
        return slot

    def apply(
        self, layer: int, x: Any, positions: Any, gates: Any, counts: list[int]
    ) -> Any:
        torch = self.torch
        stream = torch.cuda.current_stream(self.device)
        self.count_bytes += len(counts) * 8
        flat = x.reshape(-1, x.shape[-1])
        result = torch.zeros_like(flat)
        cursor = 0
        for j, count in enumerate(counts):
            if not count:
                continue
            slot = self.fetch(layer, j)
            if self.timeline:
                wait_start = self.timeline.mark(stream)
            slot.consume(stream)
            if self.timeline:
                compute_start = self.timeline.end("wait", wait_start, stream)
            inner, width = self.d.blocks[layer, j]["gate"].shape
            end = cursor + count
            ids = positions[cursor:end]
            split = 2 * inner * width
            try:
                gate, up = torch.nn.functional.linear(
                    flat[ids], slot.device[:split].view(2 * inner, width)
                ).chunk(2, -1)
                out = torch.nn.functional.linear(
                    torch.nn.functional.silu(gate) * up,
                    slot.device[split:].view(width, inner),
                )
                result.index_add_(0, ids, out * gates[cursor:end, None])
            finally:
                if self.timeline:
                    slot.used = self.timeline.end("kernel", compute_start, stream)
                else:
                    slot.used = torch.cuda.Event()
                    slot.used.record(stream)
            cursor = end
        if cursor != gates.numel():
            raise DomainError("INTEGRITY")
        return result.view_as(x)

    def close(self) -> None:
        for slot in self.slots:
            for event in (slot.ready, slot.used):
                if event is not None:
                    event.synchronize()
        self.slots.clear()
        self.scratch.release()


def _cuda_forward(module: Any, hidden: Any) -> tuple[Any, Any]:
    start = now()
    _, positions, gates, counts, logits = module.router(
        hidden.reshape(-1, hidden.shape[-1])
    )
    module.accel.router_ns += now() - start
    return module.accel.apply(
        module.layer_index, hidden, positions, gates, counts
    ), logits


class CudaPaged(Paged):
    """Backend experimental. O pool do construtor limita a área do host."""

    accel: Accelerator | None = None

    def __init__(
        self, *args: Any, device_limit: int, device: str = "cuda:0", **kwargs: Any
    ):
        super().__init__(*args, **kwargs)
        self.target = device
        self.device_limit = device_limit

    def open(self) -> None:
        slots, limit, device = self.pool.slots, self.device_limit, self.target
        if self.dispatch.control.mode != "lru" or self.pool.layers or self.pool.entries:
            raise DomainError("CONFIG")
        torch = import_module("torch")
        if not torch.cuda.is_available():
            raise DomainError("RESOURCE")
        try:
            super().open()
            common = sum(r["bytes"] for r in inventory(self.model))
            available = min(limit, torch.cuda.mem_get_info(device)[0])
            if common >= available:
                raise DomainError("RESOURCE")
            self.accel = Accelerator(
                self.dispatch, slots, self.pool.limit, available - common, device
            )
            self.model.to(device=device)
            self.device = device
            for layer in self.model.model.layers:
                moe = layer.block_sparse_moe
                moe.accel = self.accel
                moe.forward = MethodType(_cuda_forward, moe)
        except BaseException:
            self.close()
            raise

    def close(self) -> None:
        if self.accel:
            self.accel.close()
            self.accel = None
        super().close()
