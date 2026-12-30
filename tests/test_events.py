from queue import Queue
import asyncio
import json
from fastapi.testclient import TestClient
from rotalm.api.events import stream, batch
from rotalm.api.app import create_app
from rotalm.core.identity import canonical
from rotalm.worker.stream import Buffer, Producer


def test_stream(tmp_path):
    app = create_app(tmp_path, workers=False)
    q = app.state.queue
    rid = q.submit("trace", {}, "a")
    other = q.submit("trace", {}, "b")
    job = q.claim()
    q.db.transition(rid, "running")
    channel = Queue(2)
    send = Producer(channel)
    q.buffer = Buffer(2)
    q.buffer.begin(rid)
    send("ó", 9)
    send("á", 10)
    send("lost", 11)
    q.buffer.drain(rid, channel)
    send("ç🌍\n", 12)
    q.buffer.drain(rid, channel)
    q.buffer.end(rid)
    q.db.transition(rid, "finalizing")
    key = q.db.publish(rid, canonical({"output_count": 4}))
    q.finish(job, "succeeded", key)
    assert all(e.type != "token" for e in batch(q, other, 0)[0])
    events, done = batch(q, rid, 0)
    assert done and sum(e.type == "warning" for e in events) == 2
    assert events[-2].type == "metric" and events[-1].type == "end"
    ids = [e.seq for e in events]
    assert ids == sorted(set(ids))
    url = "http://127.0.0.1:8765"
    path = f"/api/v1/runs/{rid}/events"
    with TestClient(app, base_url=url, headers={"X-RotaLM": "1", "Origin": url}) as c:
        assert c.get(path).status_code == 401
        c.post("/api/v1/session", json={"code": app.state.code})
        skip = next(e.seq for e in events if e.type == "token")
        data = c.get(path, headers={"Last-Event-ID": str(skip)})
        received = [
            json.loads(s[6:]) for s in data.text.splitlines() if s.startswith("data: ")
        ]
        assert all(e["seq"] > skip and e["sent_ns"] for e in received)
        assert [e["data"]["text"] for e in received if e["type"] == "token"] == [
            "ç🌍\n"
        ]
        assert c.get(path, headers={"Last-Event-ID": str(ids[-1])}).status_code == 204
        app.state.until = 0
        assert c.get(path).status_code == 401
    assert "🌍" not in str(batch(q, rid, 0))
    assert any(e.type == "warning" for e in batch(q, rid, 0)[0])


def test_close(tmp_path):
    app = create_app(tmp_path, workers=False)
    q = app.state.queue
    rid = q.submit("demo", {}, "x")

    async def run():
        output = stream(q, rid, 0, lambda: True)
        assert "queued" in await anext(output)
        await output.aclose()
        assert q.state(rid) == "queued"
        q.cancel(rid)
        assert [x async for x in stream(q, rid, 0, lambda: False)] == []
        assert "cancelled" in [x async for x in stream(q, rid, 0, lambda: True)][-1]

    asyncio.run(run())
