"""Servidor isolado para Playwright. Código de uso único em pipe privado."""

from tempfile import TemporaryDirectory
from pathlib import Path
from threading import Thread
import json
import socket
import time
import psutil
import uvicorn
from rotalm.api.app import create_app


def main() -> None:
    with TemporaryDirectory() as folder, socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
        app = create_app(Path(folder), port=port, rate=600)
        server = uvicorn.Server(
            uvicorn.Config(
                app,
                host="127.0.0.1",
                port=port,
                ws="none",
                proxy_headers=False,
                access_log=False,
                log_level="error",
            )
        )
        signal = Path(folder) / "shutdown"
        parent = psutil.Process().parent()
        print(
            json.dumps(
                dict(
                    url=f"http://127.0.0.1:{port}",
                    code=app.state.code,
                    signal=str(signal),
                )
            ),
            flush=True,
        )

        def stop() -> None:
            while not signal.exists() and parent and parent.is_running():
                time.sleep(0.15)
            server.should_exit = True

        Thread(target=stop, daemon=True).start()
        server.run(sockets=[sock])


if __name__ == "__main__":
    main()
