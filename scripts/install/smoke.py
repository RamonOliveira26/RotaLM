"""Executar via Python instalado com -I. Estado e porta descartáveis."""

from pathlib import Path
import os
import re
import socket
import sys
import tempfile
from threading import Thread
from time import monotonic, sleep
from urllib.request import build_opener, ProxyHandler

import rotalm
import uvicorn
from rotalm.api.app import create_app


def smoke() -> None:
    package = Path(str(rotalm.__file__)).resolve()
    assert package.is_relative_to(Path(sys.prefix).resolve())
    assert (package.parent / "examples/public/manual.jsonl").is_file()
    with (
        tempfile.TemporaryDirectory() as temp,
        socket.socket() as busy,
        socket.socket() as server,
    ):
        os.environ["ROTALM_STATE"] = temp
        try:
            busy.bind(("127.0.0.1", 8765))
        except OSError:
            pass
        server.bind(("127.0.0.1", 0))
        port = server.getsockname()[1]
        assert port != 8765
        app = create_app(Path(temp), port=port)
        session = uvicorn.Server(uvicorn.Config(app, log_level="error", ws="none"))
        t = Thread(target=session.run, kwargs={"sockets": [server]})
        t.start()
        try:
            deadline = monotonic() + 60
            while not session.started and t.is_alive() and monotonic() < deadline:
                sleep(0.05)
            get = build_opener(ProxyHandler({})).open
            origin = f"http://127.0.0.1:{port}"
            with get(origin, timeout=15) as response:
                html = response.read().decode()
            assets = re.findall(r'(?:src|href)="([^"]+)"', html)
            assert len(assets) >= 2 and all(
                a == "/rotalm.svg" or a.startswith("/assets/") for a in assets
            )
            for path in assets:
                with get(origin + path, timeout=15) as response:
                    assert response.read(8)
            print("installed, occupied port, local assets", len(assets))
        finally:
            session.should_exit = True
            t.join(30)
            assert not t.is_alive()


if __name__ == "__main__":
    smoke()
