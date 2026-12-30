"""Progresso por par conferido contra o plano imutável."""

from pydantic import BaseModel
import json
import re
from rotalm.storage.catalog import Catalog
from rotalm.core.errors import DomainError
from rotalm.bench.protocol import Study
from rotalm.bench.runner import results


class Progress(BaseModel):
    run_id: str
    study: Study
    sha256: str
    status: str
    pairs: int
    completed: int
    failures: int
    ahead: int


def progress(db: Catalog, run: str) -> Progress:
    with db.connect() as c:
        row = c.execute(
            "SELECT body,state,jobs.rowid FROM jobs JOIN runs ON run=id WHERE run=? AND op='campaign'",
            (run,),
        ).fetchone()
        if not row:
            raise DomainError("RESOURCE")
        body = json.loads(row[0])
        ahead = (
            c.execute(
                "SELECT COUNT(*) FROM jobs JOIN runs ON run=id WHERE run!=? AND (owner IS NOT NULL OR (state='queued' AND (priority=0 OR jobs.rowid<?)))",
                (run, row[2]),
            ).fetchone()[0]
            if row[1] == "queued"
            else 0
        )
    cid = body.get("resume", run)
    root = db.root / "campaigns" / cid
    if not re.fullmatch("[a-f0-9]{32}", cid) or root.resolve() != root:
        raise DomainError("INTEGRITY")
    try:
        study = Study.model_validate(body["study"])
        pairs = study.pairs()
        done: set[tuple[int, str]] = set()
        failures = 0
        if (root / "plan.json").is_file() and any(root.glob("attempt-*.json")):
            for r in results(root, study):
                i = r["pair"]["id"]
                if (
                    not 0 <= i < len(pairs)
                    or pairs[i] != r["pair"]
                    or r["arm"] not in ("A", "B")
                ):
                    raise ValueError
                if r["status"] == "pass":
                    done.add((i, r["arm"]))
                else:
                    failures += 1
        total = sum((i, "A") in done and (i, "B") in done for i in range(len(pairs)))
        return Progress(
            run_id=run,
            study=study,
            sha256=study.digest,
            status=row[1],
            pairs=len(pairs),
            completed=total,
            failures=failures,
            ahead=ahead,
        )
    except (OSError, KeyError, ValueError, TypeError) as exc:
        raise DomainError("INTEGRITY") from exc
