"""Formulários opacos para respostas públicas autorizadas."""

import json
import secrets
from argparse import Namespace
from pathlib import Path
from rotalm.storage.catalog import Catalog
from rotalm.core.errors import DomainError
from rotalm.core.identity import new_id, canonical
from rotalm.bench.quality import Answer, blind
from rotalm.data.tasks import tasks
from rotalm.model.registry import state_root
from pydantic import BaseModel, ConfigDict, Field
import sqlite3


class Grade(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")
    correct: int = Field(ge=0, le=50)
    follows: int = Field(ge=0, le=30)
    clarity: int = Field(ge=0, le=20)


class Ballot(BaseModel):
    model_config = ConfigDict(extra="forbid")
    reviewer: str = Field(pattern=r"^[a-zA-Z0-9_-]{2,32}$")
    grades: dict[str, Grade]


def create(db: Catalog, task: str, answers: dict[str, str]) -> str:
    identifier = new_id()
    item = next((x for x in tasks() if x.id == task), None)
    if (
        not item
        or not isinstance(answers, dict)
        or not 2 <= len(answers) <= 8
        or any(
            not k or not isinstance(v, str) or not v.strip() or len(v) > 16384
            for k, v in answers.items()
        )
    ):
        raise ValueError
    forms, mapping = blind(
        item,
        [Answer(task, k, v, "eos", 0) for k, v in answers.items()],
        secrets.randbits(64),
    )
    with db.connect(True) as c:
        c.execute(
            "CREATE TABLE IF NOT EXISTS reviews(id TEXT PRIMARY KEY,task TEXT,forms BLOB,mapping BLOB)"
        )
        c.execute(
            "CREATE TABLE IF NOT EXISTS ballots(id TEXT REFERENCES reviews,reviewer TEXT,scores BLOB, PRIMARY KEY(id,reviewer))"
        )
        c.execute(
            "INSERT INTO reviews VALUES(?,?,?,?)",
            (identifier, task, canonical(forms), canonical(mapping)),
        )
    return identifier


def forms_for(db: Catalog, key: str) -> list[dict[str, str]]:
    with db.connect() as c:
        if c.execute("SELECT 1 FROM sqlite_master WHERE name='reviews'").fetchone():
            row = c.execute("SELECT forms FROM reviews WHERE id=?", (key,)).fetchone()
            if row:
                return list(json.loads(row[0]))
    raise DomainError("RESOURCE")


def record(db: Catalog, key: str, body: Ballot) -> None:
    if set(body.grades) != {v["id"] for v in forms_for(db, key)}:
        raise DomainError("CONFIG")
    try:
        with db.connect(True) as c:
            c.execute(
                "INSERT INTO ballots VALUES(?,?,?)",
                (key, body.reviewer, canonical(body.model_dump()["grades"])),
            )
    except sqlite3.IntegrityError as e:
        raise DomainError("INTEGRITY") from e


def command(args: Namespace) -> int:
    try:
        with Path(args.responses).open("rb") as f:
            data = f.read(262145)
        if len(data) > 262144:
            raise ValueError
        print(create(Catalog(state_root().parent), args.task, json.loads(data)))
        return 0
    except (ValueError, OSError, DomainError):
        print("Confira a tarefa e as respostas públicas.")
        return 2
