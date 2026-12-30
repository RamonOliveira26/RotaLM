import base64
from typing import Any, Literal
from fastapi import FastAPI
from pydantic import BaseModel, ConfigDict
from rotalm.reports.render import collect, render
from rotalm.reports.bundle import make, verify
from rotalm.reports.review import Ballot, forms_for, record
from rotalm.core.errors import DomainError
from rotalm.core.analysis import summarize
from rotalm.storage.catalog import Catalog


class ReportRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    run: str
    against: str | None = None
    details: bool = False
    format: Literal["html", "md", "json", "pdf", "zip"]


class BundleUpload(BaseModel):
    data: str


def mount(app: FastAPI, prefix: str) -> None:
    db: Catalog = app.state.db

    @app.post(prefix + "/reports/download")
    def report_download(body: ReportRequest) -> dict[str, str]:
        try:
            if body.details:
                for key in (body.run, body.against):
                    if key:
                        params = summarize(db, key).parameters
                        if params["profile"] == "granite-cpu" and not params["example"]:
                            raise DomainError("CONFIG")

            if body.format == "zip":
                binary = make(db, body.run, body.against, body.details)
            else:
                binary = render(
                    collect(db, body.run, body.against, body.details), body.format
                )
            if len(binary) > 16 * 1024**2:
                raise DomainError("RESOURCE")
            return dict(data=base64.b64encode(binary).decode())
        except (ValueError, TypeError, KeyError, OSError) as e:
            raise DomainError("INTEGRITY") from e

    @app.post(prefix + "/reports/verify")
    def verify_upload(body: BundleUpload) -> dict[str, Any]:
        try:
            return verify(base64.b64decode(body.data, validate=True))
        except ValueError as e:
            raise DomainError("INTEGRITY") from e

    @app.get(prefix + "/reviews/{key}")
    def blind_forms(key: str) -> list[dict[str, str]]:
        return forms_for(db, key)

    @app.post(prefix + "/reviews/{key}")
    def submit_grades(key: str, body: Ballot) -> dict[str, bool]:
        record(db, key, body)
        return dict(saved=True)
