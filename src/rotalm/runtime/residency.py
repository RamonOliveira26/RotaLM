"""Residência física por chamada do roteador. Um proprietário de inferência."""

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Protocol, TYPE_CHECKING
from rotalm.runtime.pool import Pool, Key
from rotalm.core.errors import DomainError

if TYPE_CHECKING:
    from rotalm.runtime.dispatch_cpu import Dispatcher


class DeviceTransfer(Protocol):
    def copy_from_host(self, key: Key, source: memoryview) -> int: ...


@dataclass(frozen=True)
class Access:
    layer: int
    before: tuple[int, ...]
    hits: tuple[int, ...]
    misses: tuple[int, ...]
    after: tuple[int, ...]
    loads: int
    read_bytes: int


class Residency:
    def __init__(self, mode: str = "lru", fixed: tuple[tuple[int, int], ...] = ()):
        if (
            mode not in ("lru", "none", "fixed", "full")
            or (fixed and mode != "fixed")
            or len(set(fixed)) != len(fixed)
        ):
            raise DomainError("CONFIG")
        self.mode, self.fixed = mode, fixed
        self.events: list[Access] = []
        self.initial_bytes = 0
        self.owner: Pool | None = None

    def prepare(self, d: "Dispatcher") -> None:
        pool = d.pool
        if self.owner is pool:
            return
        if self.owner or pool.entries:
            raise DomainError("CONFIG")
        targets = tuple(d.blocks) if self.mode == "full" else self.fixed
        if any(pair not in d.blocks for pair in targets):
            raise DomainError("CONFIG")
        if targets:
            for partition in range(pool.layers or 1):

                def here(pair: tuple[int, int]) -> bool:
                    return not pool.layers or pair[0] == partition

                specs = [d.spec(*p) for p in d.blocks if here(p)]
                if not specs:
                    continue
                count = sum(here(p) for p in targets)
                required = count + int(count < len(specs))
                if required > pool.slots or required * max(
                    pool.round(s) for _, s, _ in specs
                ) + max(pool.round(t) for _, _, t in specs) > pool.limit // (
                    pool.layers or 1
                ):
                    raise DomainError("RESOURCE")
            before = d.store.stats.logical_bytes
            try:
                for pair in targets:
                    key, size, stage = d.spec(*pair)
                    with pool.acquire(
                        key,
                        size,
                        lambda dst, tmp: d.loader(key, dst, tmp),
                        staging=stage,
                    ):
                        pool.pinned.add(key)
            except BaseException:
                pool.pinned.clear()
                for k in list(pool.entries):
                    pool.discard(k)
                raise
            self.initial_bytes = d.store.stats.logical_bytes - before
        self.owner = pool

    @contextmanager
    def consume(self, pool: Pool, key: Key) -> Iterator[None]:
        yield

    def close(self) -> None:
        self.owner = None

    def release(self, pool: Pool, key: Key) -> None:
        if self.mode in ("fixed", "none") and key not in pool.pinned:
            pool.discard(key)

    @contextmanager
    def batch(
        self, d: "Dispatcher", layer: int, requested: list[int]
    ) -> Iterator[None]:
        self.prepare(d)
        pool = d.pool

        def state() -> tuple[int, ...]:
            with pool.lock:
                return tuple(
                    k.expert
                    for k, e in pool.entries.items()
                    if k.layer == layer and e.state in ("ready", "releasable", "in_use")
                )

        before = state()
        reads = d.reads.get(layer, 0)
        copies = d.transfers.get(layer, 0)
        keys = [d.spec(layer, j)[0] for j in requested]
        guard = set()
        with pool.lock:
            if (
                self.mode == "lru"
                and len(set(keys)) <= pool.slots
                and sum(pool.round(d.spec(layer, j)[1]) for j in set(requested))
                + max(pool.round(d.spec(layer, j)[2]) for j in requested)
                <= pool.limit // (pool.layers or 1)
            ):
                guard = set(keys).intersection(pool.entries) - pool.pinned
                pool.pinned.update(guard)
        try:
            yield
        finally:
            with pool.lock:
                pool.pinned.difference_update(guard)
        with pool.lock:
            for key in keys:
                if key in pool.entries:
                    pool.entries.move_to_end(key)
        self.events.append(
            Access(
                layer,
                before,
                tuple(j for j in requested if j in before),
                tuple(j for j in requested if j not in before),
                state(),
                d.transfers.get(layer, 0) - copies,
                d.reads.get(layer, 0) - reads,
            )
        )
