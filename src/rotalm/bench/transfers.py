"""Livro de transferências de uma tentativa com relógio comum."""

from collections import Counter
from dataclasses import dataclass
from typing import Any
from rotalm.core.identity import new_id
from rotalm.runtime.device_events import coverage
from rotalm.runtime.pool import Key
from rotalm.replay.engine import Decision


@dataclass(frozen=True)
class Event:
    id: str
    transfer: str
    key: Key
    kind: str
    time_ns: int


@dataclass
class Move:
    key: Key
    size: int
    direction: str
    speculative: bool
    start: int
    ready: int | None = None
    uses: int = 0
    retired: bool = False
    cancelled: bool = False


class Ledger:
    def __init__(self, limit: int):
        if limit <= 0:
            raise ValueError("Orçamento inválido")
        self.limit = limit
        self.moves: dict[str, Move] = {}
        self.events: list[Event] = []
        self.waits: list[tuple[int, int]] = []
        self.categories: Counter[str] = Counter()
        self.occupied = self.peak = self.search_ns = 0
        self.closed = False

    def _record(self, id: str, kind: str, time_ns: int) -> None:
        m = self.moves[id]
        if self.closed or m.retired or time_ns < m.start:
            raise ValueError("Evento inválido")
        self.events.append(Event(new_id(), id, m.key, kind, time_ns))

    def start(
        self,
        key: Key,
        size: int,
        direction: str,
        t: int,
        *,
        planned: bool = False,
        search_ns: int = 0,
    ) -> str:
        if (
            self.closed
            or size <= 0
            or min(t, search_ns) < 0
            or direction not in ("file_host", "host_device", "device_host")
            or size + self.occupied > self.limit
        ):
            raise ValueError("Reserva inválida")
        id = new_id()
        self.moves[id] = Move(key, size, direction, planned, t)
        self.search_ns += search_ns
        if planned:
            self._record(id, "plan", t)
        self._record(id, "reserve", t)
        self._record(id, "transfer", t)
        self.occupied += size
        self.peak = max(self.peak, self.occupied)
        return id

    def complete(self, id: str, t: int) -> None:
        if self.moves[id].ready is not None:
            raise ValueError("Conclusão duplicada")
        self._record(id, "ready", t)
        self.moves[id].ready = t

    def access(self, id: str, requested: int, used: int) -> None:
        m = self.moves[id]
        if m.ready is None or used < max(m.ready, requested) or requested < 0:
            raise ValueError("Uso sem conclusão")
        kind = (
            "hit" if requested >= m.ready else ("wait" if m.speculative else "demand")
        )
        self._record(id, kind, requested if requested >= m.start else m.start)
        if not m.uses:
            self._record(id, "first_use", used)
        self._record(id, "use", used)
        self.categories[kind] += 1
        m.uses += 1
        if requested < m.ready:
            self.waits.append((requested, m.ready))

    def retire(self, id: str, t: int) -> None:
        m = self.moves[id]
        if any(e.transfer == id and e.time_ns > t for e in self.events):
            raise ValueError("Retirada prematura")
        self._record(id, "cancel" if m.ready is None else "retire", t)
        m.cancelled = m.ready is None
        m.retired = True
        self.occupied -= m.size

    def finish(self, t: int) -> dict[str, Any]:
        for id, m in self.moves.items():
            if not m.retired:
                self.retire(id, t)
        self.closed = True
        delivered = [m for m in self.moves.values() if m.ready is not None]
        plans = [m for m in delivered if m.speculative]
        n = sum(self.categories.values())
        useful = sum(bool(m.uses) for m in plans)
        volume: Counter[str] = Counter()
        for m in delivered:
            volume[m.direction] += m.size
        return dict(
            transferred_bytes=dict(volume),
            cancelled=sum(m.cancelled for m in self.moves.values()),
            unused=len(plans) - useful,
            unused_bytes=sum(m.size for m in plans if not m.uses),
            accesses=n,
            objects=len({m.key for m in delivered}),
            hit=self.categories["hit"],
            wait=self.categories["wait"],
            demand=self.categories["demand"],
            precision=useful / len(plans) if plans else None,
            coverage=sum(m.uses for m in plans) / n if n else None,
            ready_rate=self.categories["hit"] / n if n else None,
            blocked_ns=coverage(self.waits)[0],
            search_ns=self.search_ns,
            peak_bytes=self.peak,
            balance_bytes=self.occupied,
        )


def simulated(rows: list[Decision]) -> dict[str, Any]:
    loads = {load.event_id: load.estimated_bytes for row in rows for load in row.loads}
    return dict(
        estimated_bytes=sum(loads.values()),
        loads=len(loads),
        transferred_bytes=None,
        blocked_ns=None,
        reason="simulação",
    )
