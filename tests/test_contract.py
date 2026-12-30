import json
import socket
import subprocess
from threading import Thread
import sys
from time import monotonic, sleep
import psutil
import pytest
import uvicorn
from rotalm.api.app import create_app
from rotalm.core.analysis import summarize
from rotalm.storage.catalog import Catalog
from scripts.client import compatible, spec, generate, CLIENT, Message, SPEC


def test_compatibility():
    doc = spec()
    old = json.loads((SPEC / "v1.json").read_bytes())
    assert compatible(old, doc)
    assert CLIENT.read_bytes() == generate(doc, Message.model_json_schema()).encode()
    del doc["paths"]["/api/v1/session"]
    assert not compatible(old, doc)


@pytest.mark.slow
def test_loopback(tmp_path):
    from rotalm.worker.queue import Queue

    parent = psutil.Process()
    children = {p.pid for p in parent.children(recursive=True)}
    db = Catalog(tmp_path)
    q = Queue(db)
    lost = q.submit("demo", {}, "lost")
    q.claim()
    with db.connect(True) as c:
        c.execute("UPDATE jobs SET start=-1,pulse=0")
    for restart in [False, True]:
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
            app = create_app(tmp_path, port=port)
            srv = uvicorn.Server(
                uvicorn.Config(
                    app,
                    host="127.0.0.1",
                    port=port,
                    access_log=False,
                    ws="none",
                    log_level="error",
                    proxy_headers=False,
                )
            )
            thread = Thread(target=srv.run, kwargs={"sockets": [sock]}, daemon=True)
            thread.start()
            try:
                end = monotonic() + 40
                while not srv.started and thread.is_alive() and monotonic() < end:
                    sleep(0.05)
                assert srv.started
                args = dict(
                    base=f"http://127.0.0.1:{port}",
                    code=app.state.code,
                    restart=restart,
                )
                assert (
                    subprocess.check_output(
                        ["node", "tests/loopback.mjs"],
                        input=json.dumps(args).encode(),
                        timeout=240,
                    ).strip()
                    == b"ok"
                )
                assert q.state(lost) == "interrupted"
                with db.connect() as c:
                    run = c.execute(
                        "SELECT run FROM jobs WHERE idem='first'"
                    ).fetchone()[0]
                assert summarize(db, run).metrics["hits"] == 3
                assert not hasattr(app.state, "model")
                assert "transformers" not in sys.modules or not hasattr(
                    app.state.services, "engine"
                )
            finally:
                srv.should_exit = True
                thread.join(45)
                assert not thread.is_alive()
    assert not any(
        child.pid not in children and "resource_tracker" not in str(child.cmdline())
        for child in parent.children(recursive=True)
    )
