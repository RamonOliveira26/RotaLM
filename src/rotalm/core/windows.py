from collections.abc import Iterable
from typing import Literal
from rotalm.core.analysis import Row, Page, page
from rotalm.core.identity import canonical
from rotalm.core.errors import DomainError

Event = Literal[
    "experts",
    "hits",
    "demand_loads",
    "waiting",
    "prediction",
    "omitted",
    "shared",
    "evicted",
]


class Window(Page):
    transfers: int | None
    captured: int


def inspect_window(
    rows: Iterable[Row],
    layer: int | None,
    phase: str | None,
    event: Event,
    offset: int,
    limit: int,
) -> Window:
    transfers: set[str] = set()
    measured = True
    captured = 0
    previous = None
    ordinal = 0
    ordinals = []

    def filtered() -> Iterable[Row]:
        nonlocal measured, previous, ordinal, captured
        seen = 0
        for r in rows:
            kind = (r.get("run_id"), r.get("request_id"))
            if kind != previous:
                previous = kind
                ordinal += 1
            if (layer is not None and layer != r["layer"]) or (
                phase and phase != r["phase"]
            ):
                continue
            if r.get(event) is not None:
                captured += 1
            if not r.get(event):
                continue
            if r.get("transfers") is None:
                measured = False
            else:
                for transfer in r["transfers"]:
                    transfers.add(transfer["event_id"])
            if offset <= seen < offset + limit:
                ordinals.append(ordinal)
            seen += 1
            yield r

    result = page(filtered(), offset=offset, limit=limit)
    for i, item in enumerate(result.items):
        item["request"] = ordinals[i]
    if len(canonical(result.model_dump())) > 950000:
        raise DomainError("RESOURCE")
    return Window(
        **result.model_dump(),
        transfers=len(transfers) if measured and result.total else None,
        captured=captured,
    )
