"""Reservas físicas por especialista, com coalescência de leitores."""

from collections import OrderedDict
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from threading import Condition
from rotalm.core.errors import DomainError


@dataclass(frozen=True)
class Key:
    revision: str
    layer: int
    expert: int
    dtype: str = "F32"


@dataclass
class Entry:
    requested: int
    charge: int
    state: str = "reserved"
    consumers: int = 0
    buffer: bytearray | None = None


class Pool:
    def __init__(
        self, limit: int, slots: int, *, layers: int | None = None, alignment: int = 64
    ):
        if min(limit, slots, alignment, layers if layers is not None else 1) < 1:
            raise ValueError("Orçamento inválido")
        self.limit, self.slots, self.layers, self.alignment = (
            limit,
            slots,
            layers,
            alignment,
        )
        self.entries: OrderedDict[Key, Entry] = OrderedDict()
        self.lock = Condition()
        self.temp: dict[int, int] = {}
        self.allocate: Callable[[int], bytearray] = bytearray
        self.peak = 0
        self.copies = 0
        self.pinned: set[Key] = set()
        self.waiting = 0

    def round(self, size: int) -> int:
        if size < 0:
            raise ValueError("Tamanho negativo")
        return size + (-size) % self.alignment

    def usage(self, layer: int | None = None) -> int:
        with self.lock:
            return sum(
                e.charge
                for k, e in self.entries.items()
                if layer is None or k.layer == layer
            ) + sum(
                value for i, value in self.temp.items() if layer is None or i == layer
            )

    def state(self, key: Key) -> str:
        with self.lock:
            return self.entries[key].state if key in self.entries else "absent"

    def _reserve(self, key: Key, size: int, stage: int, mandatory: bool) -> Entry:
        if key.layer < 0 or (self.layers and key.layer >= self.layers) or size < 1:
            raise ValueError("Reserva inválida")
        layer = key.layer if self.layers else None
        budget = self.limit // (self.layers or 1)
        charge = self.round(size)
        needed = charge + stage
        eligible = [k for k in self.entries if layer is None or k.layer == layer]
        count = len(eligible)
        used = self.usage(layer)
        victims = []
        for candidate in eligible:
            if used + needed <= budget and count < self.slots:
                break
            entry = self.entries[candidate]
            if (
                entry.state in ("ready", "releasable")
                and not entry.consumers
                and candidate not in self.pinned
            ):
                victims.append(candidate)
                used -= entry.charge
                count -= 1
        if (
            (not mandatory and self.waiting)
            or used + needed > budget
            or count >= self.slots
        ):
            raise DomainError("RESOURCE")
        for candidate in victims:
            del self.entries[candidate]
        record = Entry(size, charge)
        self.entries[key] = record
        self.temp[key.layer] = self.temp.get(key.layer, 0) + stage
        self.peak = max(self.peak, self.usage())
        return record

    @contextmanager
    def acquire(
        self,
        key: Key,
        size: int,
        load: Callable[[memoryview, memoryview], None],
        *,
        staging: int = 0,
        temporary: int = 0,
        mandatory: bool = True,
        cancelled: Callable[[], bool] = lambda: False,
    ) -> Iterator[memoryview]:
        extra = self.round(staging) + self.round(temporary)
        with self.lock:
            while key in self.entries and self.entries[key].state in (
                "reserved",
                "copying",
            ):
                if cancelled():
                    raise DomainError("CANCEL")
                self.waiting += int(mandatory)
                try:
                    self.lock.wait(0.05)
                finally:
                    self.waiting -= int(mandatory)
            if cancelled():
                raise DomainError("CANCEL")
            new = key not in self.entries
            if new:
                entry = self._reserve(key, size, extra, mandatory)
                entry.state = "copying"
            else:
                entry = self.entries[key]
                if entry.requested != size:
                    raise DomainError("INTEGRITY")
                entry.consumers += 1
                entry.state = "in_use"
                self.entries.move_to_end(key)
        if new:
            try:
                entry.buffer = self.allocate(entry.charge)
                load(
                    memoryview(entry.buffer)[:size],
                    memoryview(bytearray(self.round(staging)))[:staging],
                )
                if cancelled():
                    raise DomainError("CANCEL")
                with self.lock:
                    entry.state = "ready"
                    self.copies += 1
                    entry.consumers = 1
                    entry.state = "in_use"
            except BaseException:
                with self.lock:
                    del self.entries[key]
                raise
            finally:
                with self.lock:
                    self.temp[key.layer] -= extra
                    self.lock.notify_all()
        assert entry.buffer is not None
        view = memoryview(entry.buffer)[:size].toreadonly()
        try:
            yield view
        finally:
            view.release()
            with self.lock:
                entry.consumers -= 1
                if not entry.consumers:
                    entry.state = "releasable"
                self.lock.notify_all()

    def discard(self, key: Key) -> None:
        with self.lock:
            if (
                self.state(key) not in ("ready", "releasable", "absent")
                or key in self.pinned
            ):
                raise DomainError("RESOURCE")
            self.entries.pop(key, None)
