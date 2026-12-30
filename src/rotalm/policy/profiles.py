"""Controles de lista fixa para replay. O oráculo tem acesso ao futuro."""

from dataclasses import dataclass
from typing import Any, Literal
import numpy as np
from rotalm.data.e1 import Sample

Kind = Literal["global", "task_diagnostic", "oracle_analysis"]


@dataclass(frozen=True)
class Fixed:
    kind: Kind
    rank: Any
    hits: int
    demands: int
    initial: int

    @property
    def loads(self) -> int:
        return self.initial + self.demands - self.hits


class Profiles:
    def __init__(self, samples: list[Sample], experts: int = 256):
        if not samples or experts < 1:
            raise ValueError("Amostra vazia")
        self.experts = experts
        self.layers = samples[0].ids.shape[1]
        self.total = np.zeros((self.layers, experts), dtype=np.int64)
        self.by_task: dict[str, Any] = {}
        self.counts: dict[int, Any] = {}
        self.labels: dict[int, str] = {}
        for sample in samples:
            ids = sample.ids
            if (
                sample.prompt in self.counts
                or ids.ndim != 3
                or ids.shape[1] != self.layers
                or not ids.size
                or ids.min() < 0
                or ids.max() >= experts
            ):
                raise ValueError("Amostra incompatível")
            count = np.stack(
                [
                    np.bincount(ids[:, i, :].ravel(), minlength=experts)
                    for i in range(self.layers)
                ]
            )
            self.counts[sample.prompt] = count
            self.labels[sample.prompt] = sample.task
            self.total += count
            self.by_task.setdefault(sample.task, np.zeros_like(count))
            self.by_task[sample.task] += count

    def fixed(self, prompt: int, capacity: int, kind: Kind) -> Fixed:
        if not 1 <= capacity <= self.experts:
            raise ValueError("Capacidade inválida")
        own = self.counts[prompt]
        if kind == "oracle_analysis":
            count = own
        elif kind == "task_diagnostic":
            count = self.by_task[self.labels[prompt]] - own
        elif kind == "global":
            count = self.total - own
        else:
            raise ValueError("Perfil inválido")
        if not count.any():
            raise ValueError("Sem exemplos após excluir o pedido")
        ranking = np.argsort(-count, axis=1, kind="stable")[:, :capacity]
        ranking.flags.writeable = False
        hits = int(np.take_along_axis(own, ranking, axis=1).sum())
        return Fixed(kind, ranking, hits, int(own.sum()), int(ranking.size))
