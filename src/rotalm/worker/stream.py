"""Canal transitório de saída do processo de inferência."""

from collections import deque, OrderedDict
from queue import Empty, Full
from threading import Lock
from typing import Any
from time import monotonic

Token = tuple[int, str, int]


class Producer:
    def __init__(self, channel: Any):
        self.channel = channel
        self.count = 0

    def __call__(self, fragment: str, instant: int) -> None:
        self.count += 1
        try:
            self.channel.put_nowait((self.count, fragment, instant))
        except Full:
            pass


class Buffer:
    def __init__(self, size: int = 128, ttl: float = 300):
        self.size = size
        self.ttl = ttl
        self.data: OrderedDict[str, deque[Token]] = OrderedDict()
        self.deadlines: dict[str, float] = {}
        self.active: set[str] = set()
        self.lock = Lock()

    def _expire(self) -> None:
        for key, deadline in list(self.deadlines.items()):
            if deadline <= monotonic():
                self.data.pop(key, None)
                del self.deadlines[key]

    def begin(self, run: str) -> None:
        with self.lock:
            self._expire()
            self.active.add(run)
            self.data[run] = deque(maxlen=self.size)
            if len(self.data) > 16:
                key, _ = self.data.popitem(last=False)
                self.deadlines.pop(key, None)

    def drain(self, run: str, channel: Any) -> None:
        for _ in range(64):
            try:
                item = channel.get_nowait()
            except (Empty, EOFError, OSError):
                break
            with self.lock:
                self.data[run].append(item)

    def end(self, run: str) -> None:
        with self.lock:
            self.active.discard(run)
            self.deadlines[run] = monotonic() + self.ttl

    def snapshot(self, run: str) -> tuple[list[Token], bool]:
        with self.lock:
            self._expire()
            return list(self.data.get(run, ())), run in self.active

    def clear(self) -> None:
        with self.lock:
            for key in list(self.data):
                if key not in self.active:
                    self.data.pop(key)
                else:
                    self.data[key].clear()
            self.deadlines.clear()
