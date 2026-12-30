"""Relógios independentes para serviço, motor e cliente."""

from collections import defaultdict
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from time import perf_counter_ns
from typing import Any
from rotalm.runtime.device_events import coverage


@dataclass(frozen=True)
class Stamp:
    name: str
    time_ns: int
    domain: str
    token: int | None = None


class Timing:
    def __init__(self, clock: Callable[[], int] = perf_counter_ns):
        self.clock = clock
        self.events: list[Stamp] = []
        self.last: dict[str, int] = {}
        self.spans: dict[str, list[tuple[int, int]]] = defaultdict(list)

    def mark(
        self,
        name: str,
        *,
        token: int | None = None,
        domain: str = "service",
        time_ns: int | None = None,
    ) -> int:
        if not domain or not name:
            raise ValueError("Evento sem identificação")
        t = self.clock() if time_ns is None else time_ns
        if type(t) is not int or t < self.last.get(domain, 0):
            raise ValueError("Relógio regressivo")
        if name in ("generated", "emitted") and (token is None or token < 0):
            raise ValueError("Token ausente")
        self.events.append(Stamp(name, t, domain, token))
        self.last[domain] = t
        return t

    @contextmanager
    def region(self, name: str) -> Iterator[None]:
        a = self.mark(name + "_start")
        try:
            yield
        finally:
            self.spans[name].append((a, self.mark(name + "_end")))

    def metrics(self) -> dict[str, Any]:
        def stamps(name: str, domain: str = "service") -> list[int]:
            return [
                e.time_ns for e in self.events if e.name == name and e.domain == domain
            ]

        def one(name: str, domain: str = "service") -> int | None:
            values = stamps(name, domain)
            return values[0] if values else None

        a = one("accepted")
        b = one("finished")
        if (
            a is None
            or b is None
            or a > b
            or len(stamps("accepted")) != 1
            or len(stamps("finished")) != 1
        ):
            raise ValueError("Fronteiras de serviço inválidas")
        emitted = stamps("emitted")
        if emitted and (emitted[0] < a or emitted[-1] > b):
            raise ValueError("Emissão fora do serviço")
        gaps = [y - x for x, y in zip(emitted, emitted[1:])]
        n = len(emitted)
        engine = one("prefill_start", "engine")
        generated = one("generated", "engine")
        visible = one("visible", "client")
        sent = one("sent", "client")
        if (visible is not None and sent is not None and visible < sent) or (
            engine is not None and generated is not None and generated < engine
        ):
            raise ValueError("Região invertida")
        union, overlap = coverage(
            [pair for k in ("copy", "decision") for pair in self.spans.get(k, [])]
        )
        return dict(
            tokens=n,
            ttft_ns=emitted[0] - a if emitted else None,
            total_ns=b - a,
            tpot_ns=sum(gaps) / (n - 1) if n > 1 else None,
            decode_tokens_s=(n - 1) * 1e9 / sum(gaps) if sum(gaps) else None,
            intervals_ns=gaps,
            engine_ttft_ns=generated - engine
            if engine is not None and generated is not None
            else None,
            visible_ns=visible - sent
            if visible is not None and sent is not None
            else None,
            regions_ns={k: coverage(v)[0] for k, v in self.spans.items()},
            copy_decision_union_ns=union,
            overlap_ns=overlap,
            incompatible_clocks=sorted(
                {e.domain for e in self.events if e.domain != "service"}
            ),
            cancelled=one("cancelled") is not None,
        )
