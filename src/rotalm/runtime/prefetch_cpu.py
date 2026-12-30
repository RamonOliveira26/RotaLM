"""Pré-carga CPU com partições por camada e uma única fila de leitura."""

from collections.abc import Callable, Iterator, Iterable
from contextlib import contextmanager
from dataclasses import dataclass, replace
from time import perf_counter_ns as now
from typing import Any
from weakref import ref
from rotalm.core.errors import DomainError
from rotalm.runtime.dispatch_cpu import Dispatcher
from rotalm.runtime.pool import Key, Pool, Entry
from rotalm.runtime.residency import Residency
from rotalm.runtime.scheduler import Scheduler, Job


@dataclass
class Transfer:
    key: Key
    start: int
    end: int | None = None
    ready: int | None = None
    first: int | None = None
    last: int | None = None
    discard: int | None = None
    size: int = 0
    entry: ref[Entry] | None = None


class Prefetch(Residency):
    def __init__(self, width: int = 1, *, sync: bool = False, capacity: int = 4):
        super().__init__()
        if width < 1 or capacity < 1:
            raise ValueError("Plano inválido")
        self.width = width
        self.sync = sync
        self.capacity = capacity
        self.jobs: dict[Key, Job] = {}
        self.log: list[Transfer] = []
        self.last_transfer: dict[Key, Transfer] = {}
        self.history: dict[int, tuple[int, ...]] = {}
        self.calculations: list[tuple[int, int]] = []
        self.wait_ns = 0
        self.failed = 0
        self.scheduler: Scheduler | None = None
        self.handles: list[Any] = []

    def prepare(self, d: Dispatcher) -> None:
        if not d.pool.layers or self.width > d.pool.slots:
            raise DomainError("CONFIG")
        if self.owner is d.pool:
            return
        super().prepare(d)
        self.d = d
        if not self.sync:
            self.scheduler = Scheduler(self._produce, self.capacity)

    def _produce(self, job: Job) -> None:
        key = job.key
        pool = self.d.pool
        _, size, stage = self.d.spec(key.layer, key.expert)
        item = Transfer(key, now())

        def read(dest: memoryview, temp: memoryview) -> None:
            item.start = now()
            self.log.append(item)
            try:
                self.d.loader(key, dest, temp)
                item.size = sum(
                    b.size for b in self.d.blocks[key.layer, key.expert].values()
                )
            finally:
                item.end = now()

        try:
            with pool.acquire(
                key,
                size,
                read,
                staging=stage,
                mandatory=job.mandatory,
                cancelled=job.cancelled.is_set,
            ):
                if item.size:
                    item.ready = now()
                    item.entry = ref(pool.entries[key])
                    self.last_transfer[key] = item
        except BaseException:
            item.discard = now()
            raise

    def plan(self, layer: int, candidates: Iterable[int]) -> None:
        if self.owner is None:
            raise DomainError("CONFIG")
        count = 0
        for j in candidates:
            if count >= self.width:
                break
            if (layer, j) not in self.d.blocks:
                raise DomainError("CONFIG")
            key = self.d.spec(layer, j)[0]
            if self.owner.state(key) != "absent" or key in self.jobs:
                continue
            count += 1
            try:
                if self.scheduler:
                    self.jobs[key] = self.scheduler.submit(key)
                else:
                    self._produce(Job(key, "sync", False, None))
            except (OSError, DomainError, MemoryError):
                self.failed += 1

    def attach(
        self, model: Any, text: str, predict: Callable[[str, int], Iterable[int]]
    ) -> None:
        if self.handles:
            raise DomainError("CONFIG")
        self.plan(0, predict(text, 0))

        def hook(target: int) -> Any:
            def ahead(module: Any, args: Any) -> None:
                self.plan(
                    target,
                    self.history[target]
                    if target in self.history
                    else predict(text, target),
                )

            return ahead

        for i, layer in enumerate(model.model.layers[:-1]):
            self.handles.append(layer.register_forward_pre_hook(hook(i + 1)))

    def _sweep(self, layer: int) -> None:
        with self.d.pool.lock:
            for key, event in list(self.last_transfer.items()):
                if (
                    key.layer == layer
                    and event.entry
                    and (
                        event.entry() is None
                        or event.entry() is not self.d.pool.entries.get(key)
                    )
                ):
                    event.discard = now()
                    del self.last_transfer[key]

    @contextmanager
    def batch(self, d: Dispatcher, layer: int, requested: list[int]) -> Iterator[None]:
        self.prepare(d)
        with d.pool.lock:
            before = tuple(
                k.expert
                for k, e in d.pool.entries.items()
                if k.layer == layer and e.state in ("ready", "releasable")
            )
        if self.scheduler:
            for key, job in list(self.jobs.items()):
                if key.layer != layer:
                    continue
                if key.expert not in requested:
                    self.scheduler.cancel(job)
                else:
                    with self.scheduler.lock:
                        if not job.done.is_set():
                            self.scheduler.submit(key, mandatory=True)
                begin = now()
                if not job.done.wait(30):
                    raise TimeoutError("Leitura pendente")
                self.wait_ns += now() - begin
                if job.error:
                    self.failed += 1
                del self.jobs[key]
        with super().batch(d, layer, requested):
            yield
        self.events[-1] = replace(
            self.events[-1],
            before=before,
            hits=tuple(j for j in requested if j in before),
            misses=tuple(j for j in requested if j not in before),
        )
        self.history[layer] = tuple(dict.fromkeys(requested))
        self._sweep(layer)

    @contextmanager
    def consume(self, pool: Pool, key: Key) -> Iterator[None]:
        event = self.last_transfer.get(key)
        start = now()
        if event and event.entry and event.entry() is pool.entries[key]:
            event.first = event.first or start
        else:
            event = None
        try:
            yield
        finally:
            end = now()
            self.calculations.append((start, end))
            if event:
                event.last = end

    def overlap_ns(self) -> int:
        return sum(
            max(0, min(t.end, b) - max(t.start, a))
            for t in self.log
            if t.end
            for a, b in self.calculations
        )

    def close(self) -> None:
        if self.scheduler:
            self.scheduler.shutdown()
        self.jobs.clear()
        for handle in self.handles:
            handle.remove()
        self.handles.clear()
        for event in self.last_transfer.values():
            event.discard = now()
        self.last_transfer.clear()
        super().close()
