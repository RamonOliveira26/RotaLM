"""Captura as escolhas da própria passagem do roteador GraniteMoe."""

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
import math
from typing import Any

from rotalm.core.errors import DomainError
from rotalm.model.granite import compatible


@dataclass(frozen=True)
class Route:
    phase: str
    step: int
    token_pos: int
    layer: int
    experts: tuple[int, ...]
    weights: tuple[float, ...]
    output_index: int | None
    logits: tuple[float, ...] | None = None


def ungroup(
    counts: list[int],
    order: list[int],
    positions: list[int],
    weights: list[float],
    k: int,
) -> list[tuple[tuple[int, ...], tuple[float, ...]]]:
    n = len(order)
    if (
        not 0 < k <= len(counts)
        or not n
        or n % k
        or sum(counts) != n
        or min(counts) < 0
        or len(positions) != n
        or len(weights) != n
        or sorted(order) != list(range(n))
    ):
        raise DomainError("INTEGRITY")
    ids = [-1] * n
    coeff = [0.0] * n
    index = 0
    for expert, count in enumerate(counts):
        for _ in range(count):
            slot = order[index]
            if slot // k != positions[index]:
                raise DomainError("INTEGRITY")
            ids[slot] = expert
            coeff[slot] = weights[index]
            index += 1
    result = []
    for i in range(0, n, k):
        group = tuple(ids[i : i + k])
        values = tuple(coeff[i : i + k])
        if (
            len(set(group)) != k
            or not all(math.isfinite(v) and v >= 0 for v in values)
            or abs(sum(values) - 1) > 1e-5
        ):
            raise DomainError("INTEGRITY")
        result.append((group, values))
    return result


@contextmanager
def observe(
    model: Any,
    emit: Callable[[tuple[Route, ...]], None],
    *,
    limit: int = 128,
    include_logits: bool = False,
) -> Iterator[None]:
    compatible()
    if limit < 1:
        raise DomainError("CONFIG")
    pending: list[Route] = []
    handles = []
    step = -1
    valid: list[bool] = []
    positions: list[int] = []

    def begin(module: Any, args: Any, kwargs: dict[str, Any]) -> None:
        nonlocal step, valid, positions
        mask = kwargs["attention_mask"]
        inputs = kwargs["input_ids"]
        if inputs.shape[0] != 1 or (step >= 0 and inputs.shape[1] != 1):
            raise DomainError("CONFIG")
        step += 1
        full = mask[0].bool()
        valid = full[-inputs.shape[1] :].tolist()
        positions = (full.long().cumsum(0) - 1)[-inputs.shape[1] :].tolist()

    def flush() -> None:
        if pending:
            block = tuple(pending)
            pending.clear()
            emit(block)

    def handler(layer: int) -> Callable[..., None]:
        def capture(router: Any, args: Any, output: Any) -> None:
            order, batch, gates, counts, logits = output
            groups = ungroup(
                counts, order.tolist(), batch.tolist(), gates.tolist(), router.top_k
            )
            if len(groups) != len(valid):
                raise DomainError("INTEGRITY")
            last = max((i for i, keep in enumerate(valid) if keep), default=-1)
            for i, (experts, weights) in enumerate(groups):
                if not valid[i]:
                    continue
                pending.append(
                    Route(
                        "prefill" if step == 0 else "decode",
                        step,
                        positions[i],
                        layer,
                        experts,
                        weights,
                        step if i == last else None,
                        tuple(logits[i].tolist()) if include_logits else None,
                    )
                )
                if len(pending) == limit:
                    flush()

        return capture

    try:
        handles.append(model.register_forward_pre_hook(begin, with_kwargs=True))
        for i, layer in enumerate(model.model.layers):
            handles.append(
                layer.block_sparse_moe.router.register_forward_hook(handler(i))
            )
        yield
        flush()
    finally:
        for hook in reversed(handles):
            hook.remove()
