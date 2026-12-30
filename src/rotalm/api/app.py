"""Borda HTTP local com autorização efêmera por processo."""

import asyncio
from collections import deque
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from pathlib import Path
import secrets
from time import monotonic
from typing import Any
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field
from rotalm.core.errors import DomainError
from rotalm.core.services import Local, Services
from rotalm.model.registry import state_root
from rotalm.storage.catalog import Catalog
from rotalm.worker.queue import Queue, Supervisor

HOST = "127.0.0.1"
PREFIX = "/api/v1"
LIMIT = 1024 * 1024


class Session(BaseModel):
    schema_version: int
    expires_s: int


class Capabilities(BaseModel):
    schema_version: int
    capabilities: dict[str, Any]
    models: list[str]
    policies: list[str]
    revision: str
    examples: list[str]


class Pairing(BaseModel):
    model_config = ConfigDict(extra="forbid")
    code: str = Field(min_length=1, max_length=128, pattern=r"^[a-zA-Z0-9_-]+$")


def reject(status: int, code: str = "CONFIG") -> JSONResponse:
    data = DomainError(code).public()
    if status in (401, 403):
        data.update(
            code="SESSION",
            message="Sessão local ausente, expirada ou não autorizada.",
            action="Confira a origem e o código do terminal.",
        )
    return JSONResponse(data, status_code=status)


class Boundary:
    def __init__(self, app: Any, port: int, clock: Callable[[], float], limit: int):
        self.app = app
        self.host = f"{HOST}:{port}"
        self.origin = "http://" + self.host
        self.clock = clock
        self.limit = limit
        self.calls: deque[float] = deque()
        self.active = 0

    async def __call__(self, scope: Any, receive: Any, send: Any) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        request = Request(scope, receive)
        headers = request.headers
        mutating = request.method not in ("GET", "HEAD")
        now = self.clock()
        while self.calls and self.calls[0] <= now - 60:
            self.calls.popleft()
        if (
            headers.getlist("host") != [self.host]
            or headers.getlist("origin") not in ([], [self.origin])
            or headers.get("sec-fetch-site") == "cross-site"
        ):
            await reject(403)(scope, receive, send)
            return
        if self.active >= 24 or len(self.calls) >= self.limit:
            await reject(429, "RESOURCE")(scope, receive, send)
            return
        self.calls.append(now)
        if mutating and (
            headers.get("origin") != self.origin or headers.get("x-rotalm") != "1"
        ):
            await reject(403)(scope, receive, send)
            return
        state = request.app.state
        if request.url.path.startswith("/api/") and request.url.path not in (
            PREFIX + "/health",
            PREFIX + "/session",
        ):
            token = request.cookies.get("rotalm", "")
            if (
                not state.ticket
                or not secrets.compare_digest(token.encode(), state.ticket.encode())
                or now >= state.until
            ):
                await reject(401)(scope, receive, send)
                return
        self.active += 1
        try:
            body = bytearray()
            while True:
                msg = await receive()
                if msg["type"] == "http.disconnect":
                    return
                body.extend(msg.get("body", b""))
                if len(body) > (
                    23 * LIMIT
                    if request.url.path == PREFIX + "/reports/verify"
                    else LIMIT
                ):
                    await reject(413, "RESOURCE")(scope, receive, send)
                    return
                if not msg.get("more_body"):
                    break
            delivered = False

            async def replay() -> Any:
                nonlocal delivered
                if delivered:
                    return await receive()
                delivered = True
                return dict(type="http.request", body=bytes(body), more_body=False)

            started = False

            async def secure(message: Any) -> None:
                nonlocal started
                if message["type"] == "http.response.start":
                    started = True
                    message["headers"].extend(
                        [
                            (b"cache-control", b"no-store"),
                            (b"x-content-type-options", b"nosniff"),
                            (b"referrer-policy", b"no-referrer"),
                            (
                                b"content-security-policy",
                                b"default-src 'self'; object-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'",
                            ),
                        ]
                    )
                await send(message)

            try:
                await self.app(scope, replay, secure)
            except Exception:
                # Nunca encaminhar exceção com entrada do usuário ao logger ASGI.
                if started:
                    raise RuntimeError("Fluxo interrompido") from None
                await reject(500, "RESOURCE")(scope, replay, secure)
        finally:
            self.active -= 1


def create_app(
    root: Path,
    *,
    port: int = 8765,
    clock: Callable[[], float] = monotonic,
    rate: int = 240,
    workers: bool = True,
) -> FastAPI:
    if not 1024 <= port <= 65535 or rate < 1:
        raise ValueError("Porta ou limite inválido")
    db = Catalog(root)
    queue = Queue(db)
    supervisor = Supervisor(queue)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        if workers:
            supervisor.start()
        try:
            yield
        finally:
            app.state.ticket = None
            if workers:
                await asyncio.to_thread(supervisor.shutdown)
            queue.buffer.clear()
            with queue.lock:
                queue.private.clear()

    app = FastAPI(
        title="RotaLM",
        version="1.0.0",
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
        lifespan=lifespan,
    )
    app.state.db = db
    app.state.queue = queue
    app.state.services = Services(db, Local(True))
    app.state.code = secrets.token_urlsafe(12)
    app.state.deadline = clock() + 300
    app.state.ticket = None
    app.add_middleware(Boundary, port=port, clock=clock, limit=rate)

    @app.exception_handler(RequestValidationError)
    async def invalid(req: Request, error: RequestValidationError) -> JSONResponse:
        return reject(422)

    @app.exception_handler(DomainError)
    async def problem(req: Request, error: DomainError) -> JSONResponse:
        return JSONResponse(
            error.public(),
            status_code={"RESOURCE": 404, "INTEGRITY": 409, "CONFIG": 400}.get(
                error.code, 503
            ),
        )

    @app.get(PREFIX + "/health")
    async def health() -> dict[str, int]:
        return {"schema_version": 1}

    @app.post(PREFIX + "/session", response_model=Session)
    async def pair(body: Pairing) -> JSONResponse:
        if (
            not app.state.code
            or clock() >= app.state.deadline
            or not secrets.compare_digest(body.code, app.state.code)
        ):
            return reject(403)
        app.state.code = None
        app.state.ticket = secrets.token_urlsafe(32)
        app.state.until = clock() + 3600
        response = JSONResponse({"schema_version": 1, "expires_s": 3600})
        response.set_cookie(
            "rotalm",
            app.state.ticket,
            httponly=True,
            samesite="strict",
            max_age=3600,
            path="/api/",
        )
        return response

    @app.get(PREFIX + "/capabilities", response_model=Capabilities)
    def capabilities() -> dict[str, Any]:
        service: Services = app.state.services
        return service.resources()

    from rotalm.api.catalogs import mount

    mount(app, PREFIX)
    from rotalm.api.runs import mount as mount_runs

    mount_runs(app, PREFIX)
    from rotalm.api.events import mount as mount_events

    mount_events(app, PREFIX, clock)
    from rotalm.api.analysis import mount as mount_analysis

    mount_analysis(app, PREFIX)
    from rotalm.api.history import mount as mount_history

    mount_history(app, PREFIX)
    from rotalm.api.reports import mount as mount_reports

    mount_reports(app, PREFIX)
    from fastapi.staticfiles import StaticFiles

    assets = Path(__file__).parent / "static"
    if not assets.is_dir():
        assets = Path(__file__).resolve().parents[3] / "web" / "dist"
    if (assets / "index.html").is_file():
        app.mount("/", StaticFiles(directory=assets, html=True), name="web")
    return app


def serve(host: str, port: int, browser: bool) -> int:
    import uvicorn

    if host != HOST or not 1024 <= port <= 65535:
        return 2
    app = create_app(state_root().parent, port=port)
    url = f"http://{HOST}:{port}"
    print(f"Abra {url} e digite o código de uso único no formulário.", flush=True)
    print(app.state.code, flush=True)
    if browser:
        import webbrowser
        from threading import Timer

        Timer(1, webbrowser.open, args=(url,)).start()
    uvicorn.run(
        app,
        host=HOST,
        port=port,
        access_log=False,
        proxy_headers=False,
        limit_concurrency=32,
        timeout_keep_alive=5,
        server_header=False,
        ws="none",
    )
    return 0
