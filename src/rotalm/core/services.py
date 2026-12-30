"""Operações locais sem dependências da interface."""

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from rotalm.core.errors import DomainError
from rotalm.core.identity import Clock, new_id
from rotalm.core.hardware import Inventory, detect, report
from rotalm.core.generation import Generate, generate
from rotalm.core.simulation import demo, pilot, read_result
from rotalm.storage.catalog import Catalog
from rotalm.bench.protocol import Study
from rotalm.bench.runner import run
from rotalm.config.schema import Settings
from rotalm.model.registry import REVISION, prepare
from rotalm.model.tokenize import EXAMPLES


@dataclass(frozen=True)
class Local:
    authorized: bool

    def require(self) -> None:
        if not self.authorized:
            raise DomainError("CONFIG")


@dataclass(frozen=True)
class Event:
    operation: str
    id: str
    time_ns: int
    schema_version: int = 1


class Services:
    def __init__(
        self,
        db: Catalog,
        access: Local,
        *,
        clock: Clock = Clock(),
        emit: Callable[[Event], None] = lambda e: None,
        device: Callable[[], Inventory] = detect,
    ):
        self.db = db
        self.clock = clock
        self.emit = emit
        self.device = device
        self.access = access

    def begin(self, op: str, id: str = "") -> None:
        self.access.require()
        self.emit(Event(op, id, self.clock.tick()))

    def resources(self) -> dict[str, Any]:
        self.begin("resources")
        return dict(
            schema_version=1,
            capabilities=report(self.device()),
            models=["mini", "granite-cpu"],
            revision=REVISION,
            policies=["native", "lru", "contextual"],
            examples=sorted(EXAMPLES),
        )

    def prepare_model(self, local: Path | None = None) -> dict[str, object]:
        self.begin("prepare")
        return prepare(self.db.root / "models", local)

    def generate(
        self,
        request: Generate,
        sink: Callable[[str], None],
        identifier: str | None = None,
    ) -> dict[str, Any]:
        self.begin("trace" if request.trace else "generate")
        return generate(request, self.db, identifier or self.db.create(), sink)

    def simulate(self, settings: Settings) -> dict[str, Any]:
        self.begin("simulate")
        if settings.mode != "simulation":
            raise DomainError("CONFIG")
        if settings.source == "synthetic":
            return demo(settings)
        if settings.source != "public_trace":
            raise DomainError("CONFIG")
        identifier = self.db.create()
        self.db.transition(identifier, "preparing")
        self.db.transition(identifier, "running")
        try:
            result = pilot(self.db, identifier, settings, True)
            self.db.transition(identifier, "finalizing")
            self.db.transition(identifier, "succeeded")
            return dict(run_id=identifier, **result)
        except Exception:
            self.db.transition(identifier, "failed", "internal")
            raise

    def plan(self, study: Study) -> dict[str, Any]:
        self.begin("plan")
        return dict(plan=study.payload(), sha256=study.digest, blocked=study.blockers())

    def execute(self, study: Study) -> dict[str, Any]:
        self.begin("execute")
        id = new_id()
        return dict(campaign=id, **run(study, self.db.root / "campaigns" / id))

    def inspect(self, id: str) -> dict[str, Any]:
        self.begin("inspect", id)
        return read_result(self.db, id)

    def artifact(self, id: str, key: str) -> bytes:
        self.begin("artifact", id)
        return self.db.read(id, key)
