"""Jornada de instalação isolada sem importação da árvore de desenvolvimento."""

import argparse
import base64
from contextlib import contextmanager
from collections.abc import Iterator, Callable
from http.cookiejar import CookieJar
import json
import os
from pathlib import Path
import platform
import shutil
import socket
import subprocess
import sys
import tempfile
from threading import Thread
from time import monotonic, sleep
from typing import Any
from urllib.error import HTTPError
from urllib.request import Request, ProxyHandler, HTTPCookieProcessor, build_opener
from uuid import uuid4


@contextmanager
def service(root: Path) -> Iterator[tuple[Callable[..., Any], list[str]]]:
    import uvicorn
    import rotalm
    from rotalm.api.app import create_app

    assert sys.flags.isolated and Path(str(rotalm.__file__)).is_relative_to(sys.prefix)
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
        origin = f"http://127.0.0.1:{port}"
        app = create_app(root, port=port, rate=2000)
        server = uvicorn.Server(uvicorn.Config(app, ws="none", log_level="error"))
        thread = Thread(target=server.run, kwargs={"sockets": [listener]})
        thread.start()
        jar = CookieJar()
        opener = build_opener(ProxyHandler({}), HTTPCookieProcessor(jar))

        def call(path: str, body: dict[str, Any] | None = None) -> Any:
            req = Request(
                origin + "/api/v1/" + path,
                headers={
                    "Origin": origin,
                    "X-RotaLM": "1",
                    "Content-Type": "application/json",
                },
                data=None if body is None else json.dumps(body).encode(),
            )
            with opener.open(req, timeout=60) as r:
                return json.load(r)

        try:
            deadline = monotonic() + 90
            while not server.started and thread.is_alive() and monotonic() < deadline:
                sleep(0.05)
            assert server.started
            with opener.open(origin, timeout=15) as r:
                assert b"RotaLM" in r.read()
            secret = app.state.code
            assert call("session", {"code": secret})["expires_s"] == 3600
            yield call, [secret, app.state.ticket]
        finally:
            server.should_exit = True
            thread.join(60)
            assert not thread.is_alive() and not app.state.ticket


def journey(root: Path, folder: Path) -> None:
    def wait(run: str) -> None:
        end = monotonic() + 600
        while monotonic() < end:
            status = api("runs/" + run)["status"]
            if status == "succeeded":
                return
            if status in {"blocked", "interrupted", "failed", "cancelled"}:
                raise RuntimeError(status)
            sleep(0.75)
        raise TimeoutError()

    bait = uuid4().hex
    with service(root) as (api, secrets):
        assert "email-pt" in api("examples")
        try:
            api("runs", {"key": "refused", "text": bait})
        except HTTPError as e:
            assert e.code == 400 and bait.encode() not in e.read()
        else:
            raise AssertionError("Texto inesperado")
        try:
            api(
                "lab",
                dict(
                    key="selection",
                    resource="mini",
                    policy="lru",
                    tau=0.5,
                    capacity=2,
                    consent=False,
                ),
            )
        except HTTPError as e:
            assert e.code == 400
        else:
            raise AssertionError("Seleção sem consentimento")
        a, b, c = [
            api("runs", dict(key=str(i), policy=p))["run_id"]
            for i, p in enumerate(("lru", "fifo", "none"))
        ]
        assert api(f"runs/{c}/cancel", {})["status"] == "cancelled"
        wait(a)
        wait(b)
        assert api(f"runs/{a}/summary")["metrics"]["hits"] == 3
        assert api(f"runs/{a}/routes")["total"] == 4
        assert "hits" in api("comparisons", dict(left=a, right=b))["differences"]
        study = dict(
            settings=dict(policy="contextual", paired_with="lru"), cache=["cold"]
        )
        plan = api("campaigns/plan", study)
        campaign = api(
            "campaigns", dict(key="study", study=study, sha256=plan["sha256"])
        )["run_id"]
        wait(campaign)
        assert api("campaigns/" + campaign + "/effects")
        for fmt in ("html", "zip"):
            blob = api("reports/download", {"run": a, "against": b, "format": fmt})[
                "data"
            ]
            raw = base64.b64decode(blob, validate=True)
            assert raw and bait.encode() not in raw
            if fmt == "zip":
                assert api("reports/verify", {"data": blob})["rows"] == 2
                (folder / "control.zip").write_bytes(raw)
        (folder / "id").write_text(a)
    with service(root) as (api, other):
        assert other != secrets and api("runs/" + a)["status"] == "succeeded"
        assert api("runs/" + c)["status"] == "cancelled"
    for path in root.rglob("*"):
        if path.is_file():
            data = path.read_bytes()
            assert all(
                marker.encode() not in data for marker in [bait, *secrets, *other]
            )


def accept(kit: Path, out: Path) -> None:
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        home = work / "Teste de instalação"
        clone = work / "journey.py"
        shutil.copyfile(__file__, clone)
        env = {
            k: v
            for k, v in os.environ.items()
            if k not in ("PYTHONPATH", "PYTHONHOME", "VIRTUAL_ENV", "ROTALM_STATE")
        }
        env.update(
            HF_HUB_OFFLINE="1",
            HF_HUB_DISABLE_TELEMETRY="1",
            PYTHONUTF8="1",
            ROTALM_STATE=str(home / "data"),
        )
        host = env.get("ROTALM_PYTHON", sys.executable)

        def invoke(py: str | Path, *args: str | Path) -> bytes:
            return subprocess.check_output(
                [py, "-I", *args], cwd=work, env=env, timeout=1500
            )

        invoke(host, kit / "install.py", home, "offline")
        key = (home / "current").read_text().strip()
        py = (
            home
            / "versions"
            / key
            / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
        )

        def cli(*args: str) -> bytes:
            return invoke(host, kit / "launch.py", home, *args)

        version = cli("--version").decode().strip()
        assert json.loads(cli("doctor", "--json"))["offline_diagnostics"]
        checks = json.loads(cli("verify", "--profile", "offline"))
        assert checks["status"] == "pass" and checks["checks"]["integrity"] == "pass"
        extra = {}
        for profile in ("cpu", "cuda"):
            probe = subprocess.run(
                [py, "-I", "-m", "rotalm", "verify", "--profile", profile],
                cwd=work,
                env=env,
                capture_output=True,
                timeout=120,
            )
            if probe.returncode != 3:
                raise RuntimeError("Requer matriz dedicada do perfil real")
            extra[profile] = json.loads(probe.stdout)["status"]
        invoke(py, clone, "--journey", home / "data", work)
        cli("verify-bundle", str(work / "control.zip"))
        run = (work / "id").read_text()
        before = cli("inspect", run, "--json")
        snapshot = work / "backup"
        invoke(py, kit / "manage.py", home, "backup", snapshot)
        cli("demo", "--offline")
        invoke(py, kit / "manage.py", home, "rollback", snapshot)
        assert before == cli("inspect", run, "--json")
        cli("report", run, "--format", "md", "--output", str(work / "after.md"))
        assert (work / "after.md").stat().st_size > 100
        data = dict(
            platform=platform.system(),
            machine=platform.machine(),
            python=platform.python_version(),
            version=version,
            installed_key=key,
            offline="pass",
            checks=checks["checks"],
            cases=[
                "pair",
                "manual",
                "cancel",
                "routes",
                "compare",
                "campaign",
                "effects",
                "html",
                "zip",
                "restart",
                "privacy",
                "rollback",
            ],
            **extra,
        )
        out.write_text(json.dumps(data, indent=2))
        print(json.dumps(data))


if __name__ == "__main__":
    if sys.argv[1:2] == ["--journey"]:
        journey(Path(sys.argv[2]), Path(sys.argv[3]))
    else:
        ap = argparse.ArgumentParser()
        ap.add_argument("kit", type=Path)
        ap.add_argument("output", type=Path)
        args = ap.parse_args()
        accept(args.kit.resolve(), args.output.resolve())
