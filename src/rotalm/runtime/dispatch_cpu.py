"""Despacho CPU FP32. O pool possui todos os bytes dos especialistas."""

from dataclasses import dataclass
from importlib import import_module
from typing import Any

import numpy as np
from rotalm.core.errors import DomainError
from rotalm.runtime.residency import Residency
from rotalm.runtime.pool import Key, Pool
from rotalm.runtime.weight_store import WeightStore
from rotalm.runtime.packing import Block


@dataclass(frozen=True)
class Work:
    layer: int
    pairs: int
    groups: tuple[int, ...]
    accumulator_bytes: int
    copied_bytes: int


class Dispatcher:
    def __init__(
        self, store: WeightStore, pool: Pool, control: Residency | None = None
    ):
        self.control = control or Residency()
        self.store = store
        self.pool = pool
        self.blocks: dict[tuple[int, int], dict[str, Block]] = {}
        self.reads: dict[int, int] = {}
        self.transfers: dict[int, int] = {}
        self.native_group: tuple[int, ...] = ()
        self.work: list[Work] = []
        revisions = set()
        for b in store.pack.blocks:
            self.blocks.setdefault((b.key.layer, b.key.expert), {})[
                b.key.projection
            ] = b
            revisions.add(b.key.revision)
        if len(revisions) != 1:
            raise DomainError("INTEGRITY")
        self.revision = revisions.pop()
        for entry in self.blocks.values():
            if (
                set(entry) != {"gate", "up", "down"}
                or entry["gate"].shape != entry["up"].shape
                or entry["down"].shape != entry["gate"].shape[::-1]
                or len({b.key.dtype for b in entry.values()}) != 1
            ):
                raise DomainError("INTEGRITY")

    def spec(self, layer: int, expert: int) -> tuple[Key, int, int]:
        group = self.blocks[layer, expert]
        rows, cols = group["gate"].shape
        stage = group["gate"].size if group["gate"].key.dtype == "BF16" else 0
        return Key(self.revision, layer, expert), 3 * rows * cols * 4, stage

    def loader(self, key: Key, dest: memoryview, stage: memoryview) -> None:
        group = self.blocks[key.layer, key.expert]
        for index, name in enumerate(("gate", "up", "down")):
            b = group[name]
            part = dest[index * len(dest) // 3 : (index + 1) * len(dest) // 3]
            if b.key.dtype == "F32":
                self.store.read_into(b.key, part, len(part))
            elif b.key.dtype == "BF16":
                self.store.read_into(b.key, stage, b.size)
                words = np.frombuffer(part, dtype="<u2")
                words[0::2] = 0
                words[1::2] = np.frombuffer(stage, dtype="<u2")
            else:
                raise DomainError("ADAPTER")

        self.reads[key.layer] = self.reads.get(key.layer, 0) + sum(
            b.size for b in group.values()
        )
        self.transfers[key.layer] = self.transfers.get(key.layer, 0) + 1

    def project(self, key: Key, buf: memoryview, x: Any) -> Any:
        torch = import_module("torch")
        inner, hidden = self.blocks[key.layer, key.expert]["gate"].shape
        # A memória subjacente é do pool. Não exponha os tensores fora deste método.
        weights = torch.frombuffer(
            buf.obj, dtype=torch.float32, count=3 * hidden * inner
        )
        fused = weights[: 2 * hidden * inner].view(2 * inner, hidden)
        down = weights[2 * hidden * inner :].view(hidden, inner)
        gate, up = torch.nn.functional.linear(x, fused).chunk(2, dim=-1)
        return torch.nn.functional.linear(torch.nn.functional.silu(gate) * up, down)

    def execute(self, layer: int, x: Any, ids: Any, weights: Any) -> Any:
        torch = import_module("torch")
        if (
            x.device.type != "cpu"
            or x.dtype != torch.float32
            or x.ndim != 3
            or x.shape[0] != 1
            or ids.ndim != 2
            or ids.shape[0] != x.shape[1]
            or ids.shape != weights.shape
            or ids.dtype != torch.long
            or weights.dtype != x.dtype
            or ids.numel() == 0
            or not torch.isfinite(weights).all()
            or (weights < 0).any()
        ):
            raise DomainError("CONFIG")
        if any(len(set(group)) != len(group) for group in ids.tolist()):
            raise DomainError("INTEGRITY")
        sequence = ids.flatten()
        sorted_ids, order = sequence.sort()
        batch = order // ids.shape[1]
        return self.grouped(
            layer,
            x,
            sorted_ids,
            batch,
            weights.flatten()[order],
            sequence.tolist(),
            order,
        )

    def grouped(
        self,
        layer: int,
        x: Any,
        sorted_ids: Any,
        batch: Any,
        gates: Any,
        requested: list[int],
        order: Any,
    ) -> Any:
        torch = import_module("torch")
        with torch.inference_mode():
            flat = x.reshape(-1, x.shape[-1])
            result = torch.zeros_like(flat)
            groups, counts = torch.unique_consecutive(sorted_ids, return_counts=True)
            with self.control.batch(self, layer, requested):
                self._apply(layer, flat, result, batch, gates, groups, counts)
            self.work.append(
                Work(
                    layer,
                    len(requested),
                    tuple(groups.tolist()),
                    result.numel() * result.element_size(),
                    self.control.events[-1].read_bytes,
                )
            )
            return result.view_as(x)

    def _apply(
        self,
        layer: int,
        flat: Any,
        result: Any,
        batch: Any,
        gates: Any,
        groups: Any,
        counts: Any,
    ) -> None:
        start = 0
        for j, n in zip(groups.tolist(), counts.tolist(), strict=True):
            stop = start + n
            indices = batch[start:stop]
            key, size, stage = self.spec(layer, j)

            def load(dst: memoryview, scratch: memoryview) -> None:
                self.loader(key, dst, scratch)

            with self.pool.acquire(key, size, load, staging=stage) as buffer:
                with self.control.consume(self.pool, key):
                    projected = self.project(key, buffer, flat[indices])
                result.index_add_(0, indices, projected * gates[start:stop, None])
            self.control.release(self.pool, key)
            start = stop
