"""Tempo monotônico do usuário e intervalos locais ao dispositivo."""

from collections import defaultdict
from collections.abc import Iterable
from time import perf_counter_ns
from typing import Any

Span = tuple[int, int]


def coverage(spans: Iterable[Span]) -> tuple[int, int]:
    changes: dict[int, int] = defaultdict(int)
    for a, b in spans:
        if a < 0 or b < a:
            raise ValueError("Intervalo inválido")
        changes[a] += 1
        changes[b] -= 1
    previous = active = union = overlap = 0
    for t, delta in sorted(changes.items()):
        if active:
            union += t - previous
        if active > 1:
            overlap += t - previous
        active += delta
        previous = t
    return union, overlap


def summarize(events: Iterable[tuple[str, str, int, int]]) -> dict[str, dict[str, int]]:
    groups: dict[str, dict[str, list[Span]]] = {}
    for domain, kind, start, end in events:
        groups.setdefault(domain, {}).setdefault(kind, []).append((start, end))
    report = {}
    for domain, types in groups.items():
        busy = [
            s for k, items in types.items() if k in ("copy", "kernel") for s in items
        ]
        union, overlap = coverage(busy)
        report[domain] = {
            kind + "_ns": coverage(items)[0] for kind, items in types.items()
        }
        report[domain].update(union_ns=union, overlap_ns=overlap)
    return report


class Timeline:
    def __init__(self, torch: Any, device: str, copy: Any):
        self.torch = torch
        self.device = device
        self.host_start = perf_counter_ns()
        self.origin = self.mark(torch.cuda.current_stream(device))
        copy.wait_event(self.origin)
        self.events: list[tuple[str, Any, Any]] = []

    def mark(self, stream: Any) -> Any:
        point = self.torch.cuda.Event(enable_timing=True)
        point.record(stream)
        return point

    def end(self, kind: str, start: Any, stream: Any) -> Any:
        end = self.mark(stream)
        self.events.append((kind, start, end))
        return end

    def finish(self) -> dict[str, dict[str, int]]:
        spans = []
        for kind, begin, end in self.events:
            end.synchronize()
            spans.append(
                (
                    self.device,
                    kind,
                    round(self.origin.elapsed_time(begin) * 1e6),
                    round(self.origin.elapsed_time(end) * 1e6),
                )
            )
        stop = perf_counter_ns()
        self.events.clear()
        return summarize([*spans, ("host", "wall", self.host_start, stop)])
