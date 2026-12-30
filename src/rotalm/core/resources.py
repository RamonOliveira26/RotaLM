"""Recursos por identidade. O diretório privado é definido pelo operador."""

from typing import Literal
import json
from pathlib import Path
from pydantic import BaseModel, ConfigDict, Field
from rotalm.model import registry
from rotalm.data import e1
from rotalm.storage.catalog import Catalog
from rotalm.core.identity import fingerprint, canonical
from rotalm.core.errors import DomainError

Kind = Literal["models", "datasets", "policies", "indices"]
KINDS: tuple[Kind, ...] = ("models", "datasets", "policies", "indices")


class Policy(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    schema_version: Literal[1]
    policy: Literal["lru", "fifo", "lfu", "none", "random"]
    capacity: int = Field(ge=1, le=4)


class Resource(BaseModel):
    id: str
    kind: Kind
    revision: str = "1"
    size: int | None = None
    state: Literal["installed", "missing", "builtin", "registered"] = "builtin"
    compatible: list[str]
    config: Policy | None = None


class Page(BaseModel):
    items: list[Resource]
    next: str | None


def builtin(db: Catalog) -> list[Resource]:
    model = db.root / "models" / registry.REVISION
    data = db.root / "datasets" / e1.REV / e1.NAME

    def state(found: bool) -> Literal["installed", "missing"]:
        return "installed" if found else "missing"

    return [
        Resource(id="mini", kind="models", compatible=["native", "lru", "contextual"]),
        Resource(
            id="granite-cpu",
            kind="models",
            revision=registry.REVISION,
            compatible=["native", "lru", "contextual"],
            size=sum(v[0] for v in registry.FILES.values()),
            state=state(
                (model / "manifest.json").is_file()
                and all((model / n).is_file() for n in registry.FILES)
            ),
        ),
        Resource(
            id="manual",
            kind="datasets",
            compatible=["lru", "lfu", "fifo", "random", "none"],
        ),
        Resource(
            id="sage-e1",
            kind="datasets",
            revision=e1.REV,
            size=e1.SIZE,
            state=state(data.is_file() and data.stat().st_size == e1.SIZE),
            compatible=["lru"],
        ),
        Resource(
            id="least-stale-adapted", kind="policies", compatible=["global-replay"]
        ),
        Resource(id="native", kind="policies", compatible=["mini", "granite-cpu"]),
        Resource(
            id="lru",
            kind="policies",
            compatible=["mini", "granite-cpu", "manual", "sage-e1"],
        ),
        *(
            Resource(id=p, kind="policies", compatible=["manual"])
            for p in ("fifo", "lfu", "random", "none")
        ),
        Resource(
            id="contextual",
            kind="policies",
            compatible=["calibration", "mini", "granite-cpu"],
        ),
        *(
            Resource(id=p, kind="indices", compatible=["contextual"])
            for p in ("exact", "inverted")
        ),
    ]


class Resources:
    def __init__(self, db: Catalog):
        self.db = db
        with db.connect() as c:
            c.executescript("""
            CREATE TABLE IF NOT EXISTS configs(id TEXT PRIMARY KEY, data BLOB NOT NULL);
            CREATE TABLE IF NOT EXISTS config_usage(run TEXT REFERENCES runs, config TEXT REFERENCES configs, PRIMARY KEY(run,config));
            """)

    @staticmethod
    def item(id: str, data: bytes) -> Resource:
        return Resource(
            id=id,
            kind="policies",
            compatible=["manual"],
            size=len(data),
            state="registered",
            revision=id,
            config=Policy.model_validate_json(data),
        )

    def add(self, config: Policy) -> Resource:
        payload = config.model_dump()
        raw = canonical(payload)
        key = fingerprint(payload)
        with self.db.connect(True) as c:
            c.execute("INSERT OR IGNORE INTO configs VALUES(?,?)", (key, raw))
        return self.item(key, raw)

    def remove(self, id: str) -> None:
        self.require("policies", id)
        with self.db.connect(True) as c:
            if (
                c.execute("SELECT 1 FROM config_usage WHERE config=?", (id,)).fetchone()
                or not c.execute("DELETE FROM configs WHERE id=?", (id,)).rowcount
            ):
                raise DomainError("INTEGRITY")

    def page(self, kind: Kind, after: str = "", limit: int = 50) -> Page:
        items = [i for i in builtin(self.db) if i.kind == kind and i.id > after]
        if kind == "policies":
            with self.db.connect() as c:
                items.extend(
                    self.item(*r)
                    for r in c.execute(
                        "SELECT id,data FROM configs WHERE id>? ORDER BY id LIMIT ?",
                        (after, limit + 1),
                    )
                )
        items.sort(key=lambda x: x.id)
        return Page(
            items=items[:limit],
            next=items[limit - 1].id if len(items) > limit else None,
        )

    def require(self, kind: Kind, id: str) -> Resource:
        for row in builtin(self.db):
            if row.id == id:
                if kind != row.kind:
                    raise DomainError("CONFIG")
                return row
        with self.db.connect() as c:
            item = c.execute("SELECT id,data FROM configs WHERE id=?", (id,)).fetchone()
            if item and kind == "policies":
                return self.item(*item)
        raise DomainError("RESOURCE")


def command(local: str | None) -> int:
    from rotalm.core.services import Services, Local

    try:
        db = Catalog(registry.state_root().parent)
        if local:
            e1.prepare(Path(local))
        catalog = Resources(db)
        print(
            json.dumps(
                dict(
                    resources={k: catalog.page(k).model_dump() for k in KINDS},
                    **Services(db, Local(True)).resources(),
                )
            )
        )
        return 0
    except (OSError, ValueError, DomainError) as exc:
        error = exc if isinstance(exc, DomainError) else DomainError("INTEGRITY")
        print(json.dumps(error.public()))
        return error.status
