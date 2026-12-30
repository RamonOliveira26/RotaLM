from fastapi import FastAPI, Query, Request
from pydantic import BaseModel, ConfigDict, Field
from rotalm.core.resources import Resources, Kind, Policy, Page, Resource, KINDS
from rotalm.core.errors import DomainError


class Preparation(BaseModel):
    model_config = ConfigDict(extra="forbid")
    resource: str = Field(max_length=80)
    key: str = Field(pattern=r"^[a-zA-Z0-9_-]{1,80}$")


def mount(app: FastAPI, prefix: str) -> None:
    catalog = Resources(app.state.db)
    app.state.resources = catalog

    def listing(kind: Kind) -> None:
        @app.get(prefix + "/" + kind, operation_id="list_" + kind)
        def page(
            after: str = Query("", max_length=80), limit: int = Query(50, ge=1, le=100)
        ) -> Page:
            return catalog.page(kind, after, limit)

    for kind in KINDS:
        listing(kind)

    @app.get(prefix + "/resources/{kind}/{id}")
    def resource(kind: Kind, id: str) -> Resource:
        return catalog.require(kind, id)

    @app.post(prefix + "/policies")
    async def register(request: Request, policy: Policy) -> Resource:
        if len(await request.body()) > 4096:
            raise DomainError("CONFIG")
        return catalog.add(policy)

    @app.delete(prefix + "/policies/{id}")
    def remove(id: str) -> dict[str, str]:
        catalog.remove(id)
        return {"removed": id}

    @app.post(prefix + "/prepare", status_code=202)
    def prepare(body: Preparation) -> dict[str, str]:
        kind: Kind = "datasets" if body.resource == "sage-e1" else "models"
        row = catalog.require(kind, body.resource)
        if row.state == "builtin":
            raise DomainError("CONFIG")
        return {
            "run_id": app.state.queue.submit("prepare", dict(resource=row.id), body.key)
        }
