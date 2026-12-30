from rotalm.core.effects import strata, Effects
from rotalm.core.windows import Window, inspect_window, Event
from typing import Literal
from fastapi import FastAPI, Query, Response
from pydantic import BaseModel, ConfigDict
from rotalm.core.analysis import (
    Summary,
    Page,
    Comparison,
    summarize,
    compare,
    routes,
    page,
    export,
    download,
)


class Pair(BaseModel):
    model_config = ConfigDict(extra="forbid")
    left: str
    right: str
    exploratory: bool = False


class Export(BaseModel):
    model_config = ConfigDict(extra="forbid")
    run_id: str
    parameters: bool = False


def mount(app: FastAPI, prefix: str) -> None:
    db = app.state.db

    @app.get(prefix + "/runs/{run}/summary")
    def summary(run: str) -> Summary:
        return summarize(db, run)

    @app.get(prefix + "/runs/{run}/routes")
    def route_page(
        run: str,
        layer: int | None = Query(None, ge=0),
        start: int = Query(0, ge=0),
        stop: int = Query(2**53 - 1, gt=0),
        phase: Literal["decode", "prefill"] | None = None,
        offset: int = Query(0, ge=0),
        limit: int = Query(100, ge=1, le=256),
    ) -> Page:
        return page(
            routes(db, run),
            layer=layer,
            start=start,
            stop=stop,
            phase=phase,
            offset=offset,
            limit=limit,
        )

    @app.post(prefix + "/comparisons")
    def comparison(pair: Pair) -> Comparison:
        return compare(
            summarize(db, pair.left), summarize(db, pair.right), pair.exploratory
        )

    @app.post(prefix + "/exports")
    def prepare_export(body: Export) -> dict[str, str]:
        return {"artifact_id": export(db, body.run_id, body.parameters)}

    @app.get(
        prefix + "/artifacts/{key}",
        response_class=Response,
        responses={200: {"content": {"application/json": {}}}},
    )
    def artifact(key: str) -> Response:
        return Response(
            download(db, key),
            media_type="application/json",
            headers={"Content-Disposition": 'attachment; filename="rotalm.json"'},
        )

    @app.get(prefix + "/runs/{run}/window")
    def window(
        run: str,
        layer: int | None = Query(None, ge=0),
        phase: Literal["decode", "prefill"] | None = None,
        event: Event = "experts",
        offset: int = Query(0, ge=0),
        limit: int = Query(96, ge=1, le=192),
    ) -> Window:
        return inspect_window(routes(db, run), layer, phase, event, offset, limit)

    @app.get(prefix + "/campaigns/{run}/effects")
    def effects(run: str) -> list[Effects]:
        return strata(db, run)
