from typing import Any, Literal
from fastapi import FastAPI
from pydantic import BaseModel, ConfigDict
from rotalm.storage.inventory import inventory, discard
from rotalm.core.services import Services


class Disposal(BaseModel):
    model_config = ConfigDict(extra="forbid")
    run: str
    key: str
    action: Literal["preview", "trash", "restore", "purge"]
    confirm: str


def mount(app: FastAPI, prefix: str) -> None:
    service: Services = app.state.services

    @app.get(prefix + "/inventory")
    def history_items() -> list[dict[str, Any]]:
        service.begin("inventory")
        return inventory(service.db)

    @app.post(prefix + "/discard")
    def dispose(body: Disposal) -> dict[str, Any]:
        service.begin("discard", body.run)
        return discard(service.db, body.run, body.key, body.action, body.confirm)
