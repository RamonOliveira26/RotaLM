"""Contrastes por estrato de campanhas concluídas."""

import json
import re
from pydantic import BaseModel
from rotalm.core.analysis import manifest
from rotalm.core.errors import DomainError
from rotalm.storage.catalog import Catalog
from rotalm.bench.audit import audit
from rotalm.bench.protocol import Study


class Effects(BaseModel):
    cache: str
    primary: str
    pairs: int
    families: int
    failures: int
    gain: float | None
    interval: list[float] | None
    reason: str
    source: str


def strata(db: Catalog, run: str) -> list[Effects]:
    report = manifest(db, run)
    key = report.get("campaign", "")
    if not re.fullmatch("[a-f0-9]{32}", key):
        raise DomainError("CONFIG")
    root = db.root / "campaigns" / key
    if root.resolve() != root:
        raise DomainError("INTEGRITY")
    try:
        study = Study.model_validate(
            json.loads((root / "plan.json").read_bytes())["plan"]["study"]
        )
        if study.digest != report["sha256"]:
            raise DomainError("INTEGRITY")
        result = audit(root)
        observations = []
        for cache, verdict in result["results"].items():
            stats = verdict["metrics"]
            gain = stats["gain_pct"] or {}
            observations.append(
                Effects(
                    cache=cache,
                    primary=study.payload()["primary"],
                    pairs=stats["pairs"] - stats["missing"],
                    families=stats["families"],
                    failures=len(result["failures"]),
                    gain=gain.get("mean"),
                    interval=gain.get("ci"),
                    reason=verdict["reason"],
                    source=study.settings.source,
                )
            )
        return observations
    except (OSError, ValueError, KeyError, TypeError) as error:
        raise DomainError("INTEGRITY") from error
