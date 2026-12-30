from fastapi.testclient import TestClient
from rotalm.api.app import create_app
from rotalm.worker.queue import work
from rotalm.reports.bundle import make
from queue import Queue
from zipfile import ZipFile
from io import BytesIO


def test_canaries(tmp_path, caplog, capsys, monkeypatch):
    monkeypatch.setenv("ROTALM_STATE", str(tmp_path))
    app = create_app(tmp_path, workers=False)
    q = app.state.queue
    code = app.state.code
    url = "http://127.0.0.1:8765"
    prompt = "input-private-test"
    output = "output-private-test"
    failure = "private-test-exception"

    def error():
        raise RuntimeError(failure)

    monkeypatch.setattr(app.state.services, "resources", error)
    with TestClient(app, base_url=url) as client:
        assert client.post(
            "/api/v1/session",
            headers={"Origin": url, "X-RotaLM": "1"},
            json={"code": code},
        ).is_success
        token = app.state.ticket
        response = client.get("/api/v1/capabilities")
        assert (
            response.status_code == 500
            and response.headers["cache-control"] == "no-store"
        )
        run = q.submit("demo", {}, "unique")
        q.private[run] = prompt
        q.buffer.begin(run)
        channel = Queue()
        channel.put((1, output, 1))
        q.buffer.drain(run, channel)
        q.buffer.end(run)
        work(tmp_path, "cpu")
        with ZipFile(BytesIO(make(q.db, run))) as archive:
            raw = b"".join(archive.read(n) for n in archive.namelist())
        raw += (
            response.content
            + caplog.text.encode()
            + "".join(capsys.readouterr()).encode()
        )
        raw += b"".join(p.read_bytes() for p in tmp_path.rglob("*") if p.is_file())
        assert all(
            s.encode() not in raw for s in (prompt, output, code, token, failure)
        )
    assert not q.private and not q.buffer.data and app.state.ticket is None
