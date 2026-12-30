"""SSE v1. A ordem durável é do catálogo. Texto só no buffer do processo."""

import asyncio
from collections.abc import AsyncIterator, Callable
import json
from time import monotonic_ns, monotonic
from typing import Any, Literal
from fastapi import FastAPI, Header, Request
from fastapi.responses import StreamingResponse, Response
from pydantic import BaseModel
from rotalm.worker.queue import Queue
from rotalm.storage.catalog import NEXT
from rotalm.core.errors import DomainError


class Message(BaseModel):
    schema_version: Literal[1] = 1
    run_id: str
    seq: int
    type: Literal["progress", "token", "metric", "warning", "end", "failure"]
    data: dict[str, Any]
    sent_ns: str | None = None


def batch(q: Queue, run: str, after: int) -> tuple[list[Message], bool]:
    with q.db.connect() as c:
        rows = c.execute(
            "SELECT seq,state,utc,reason FROM events WHERE run_id=? ORDER BY seq",
            (run,),
        ).fetchall()
        if not rows:
            raise DomainError("RESOURCE")
        result = c.execute("SELECT result FROM jobs WHERE run=?", (run,)).fetchone()
    tokens, active = q.buffer.snapshot(run)
    events: list[Message] = []
    terminal = False
    metrics: dict[str, Any] = {}
    if rows[-1]["state"] == "succeeded" and result and result[0] and not active:
        try:
            payload = json.loads(q.db.read(run, result[0]))
            metrics = {
                k: payload[k]
                for k in (
                    "hits",
                    "loads",
                    "demands",
                    "input_count",
                    "output_count",
                    "routes",
                    "valid",
                    "read_bytes",
                    "capacity",
                )
                if k in payload
            }
        except (DomainError, OSError, ValueError):
            metrics = {"missing": True}

    def add(seq: int, kind: Any, **data: Any) -> None:
        if seq > after:
            events.append(Message(run_id=run, seq=seq, type=kind, data=data))

    for r in rows:
        base = r["seq"] * 10000
        state = r["state"]
        if active and state not in ("queued", "preparing", "running"):
            break
        if state not in NEXT:
            terminal = True
            if metrics:
                add(base - 1, "metric", **metrics)
            add(
                base,
                "end" if state in ("succeeded", "cancelled") else "failure",
                status=state,
                reason=r["reason"],
                utc=r["utc"],
            )
        else:
            add(base, "progress", status=state, utc=r["utc"])
        if state == "running":
            last = 0
            for index, text, instant in tokens:
                if index > last + 1 and after < base + 2 * (index - 1):
                    add(base + 2 * index - 1, "warning", code="gap", until=index - 1)
                add(
                    base + 2 * index,
                    "token",
                    index=index,
                    text=text,
                    produced_ns=str(instant),
                )
                last = index
            total = metrics.get("output_count", 0)
            if total > last and after < base + 2 * total:
                add(base + 2 * total, "warning", code="gap", until=total)
    return events, terminal


async def stream(
    q: Queue, run: str, after: int, valid: Callable[[], bool]
) -> AsyncIterator[str]:
    pulse = monotonic()
    while valid():
        events, done = await asyncio.to_thread(batch, q, run, after)
        for msg in events:
            if not valid():
                return
            msg.sent_ns = str(monotonic_ns())
            after = msg.seq
            start = monotonic()
            yield f"id: {after}\nevent: {msg.type}\ndata: {msg.model_dump_json()}\n\n"
            if monotonic() - start > 10:
                return
            pulse = monotonic()
        if done:
            return
        if monotonic() - pulse >= 5:
            yield ": heartbeat\n\n"
            pulse = monotonic()
        await asyncio.sleep(0.15)


def mount(app: FastAPI, prefix: str, clock: Callable[[], float]) -> None:
    q: Queue = app.state.queue

    @app.get(
        prefix + "/runs/{run}/events",
        responses={200: {"content": {"text/event-stream": {}}}},
        response_class=Response,
    )
    async def events(
        run: str, request: Request, last_event_id: int = Header(0, ge=0, lt=2**53)
    ) -> Response:
        ticket = app.state.ticket

        def valid() -> bool:
            return bool(
                ticket and ticket == app.state.ticket and clock() < app.state.until
            )

        status = await asyncio.to_thread(q.state, run)
        if (
            status not in NEXT
            and last_event_id
            and not (await asyncio.to_thread(batch, q, run, last_event_id))[0]
        ):
            return Response(status_code=204)
        return StreamingResponse(
            stream(q, run, last_event_id, valid), media_type="text/event-stream"
        )
