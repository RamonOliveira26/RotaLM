"""Verificações instaláveis de capacidade. Não conferem selos de pesquisa."""

from importlib import metadata
from pathlib import Path
import json
import platform
import tempfile
import hashlib
import base64

from rotalm.config.schema import Settings
from rotalm.core.hardware import detect, report
from rotalm.core.simulation import demo
from rotalm.model.registry import verify, state_root
from rotalm.core.errors import DomainError


def installed() -> str:
    dist = metadata.distribution("rotalm")
    index = "rotalm/api/static/index.html"
    paths = dist.files or []
    if index not in {str(p) for p in paths}:
        return "editable"
    for p in paths:
        if str(p).startswith("rotalm/") and p.hash:
            digest = (
                base64.urlsafe_b64encode(hashlib.sha256(p.read_binary()).digest())
                .decode()
                .rstrip("=")
            )
            if p.hash.mode != "sha256" or digest != p.hash.value:
                return "fail"
    return "pass"


def check(profile: str) -> dict[str, str]:
    result = {"integrity": installed()}
    data = demo(Settings())
    result["manual"] = (
        "pass"
        if (data["hits"], data["demands"], data["loads"], data["steps"][-1]["after"])
        == (3, 8, 5, (3, 0))
        else "fail"
    )
    from rotalm.reports.bundle import make, verify as check_bundle
    from rotalm.storage.catalog import Catalog
    from rotalm.worker.queue import Queue, work
    import os

    old = os.environ.get("ROTALM_STATE")
    try:
        with tempfile.TemporaryDirectory() as tmp:
            db = Catalog(Path(tmp))
            run = Queue(db).submit("demo", {}, "control")
            work(Path(tmp), "cpu")
            result["bundle"] = (
                "pass" if check_bundle(make(db, run))["rows"] == 1 else "fail"
            )
    finally:
        if old is None:
            os.environ.pop("ROTALM_STATE", None)
        else:
            os.environ["ROTALM_STATE"] = old
    if profile == "offline":
        return result
    caps = report(detect())
    result["device"] = "pass" if caps[profile + "_candidate"] else "blocked_external"
    result["parity"] = "blocked_external"
    result["weights"] = "blocked_external"
    if result["device"] == "pass":
        try:
            verify(state_root())
        except DomainError as e:
            if e.code != "RESOURCE":
                result["weights"] = "fail"
            return result
        result["weights"] = "pass"
        if profile == "cpu":
            from rotalm.bench.parity import run as compare

            rows = [
                v for case in ("email-pt", "python-pt") for v in compare(case).values()
            ]
            result["parity"] = (
                "pass" if len(rows) == 8 and all(v["exact"] for v in rows) else "fail"
            )
    return result


def command(profile: str) -> int:
    try:
        checks = check(profile)
    except Exception:
        checks = {"runtime": "fail"}
    status = (
        "fail"
        if "fail" in checks.values()
        else "blocked_external"
        if "blocked_external" in checks.values()
        else "pass"
    )
    print(
        json.dumps(
            dict(
                profile=profile,
                platform=platform.system(),
                version=metadata.version("rotalm"),
                status=status,
                checks=checks,
                action="Repita doctor e confira os recursos do perfil"
                if status != "pass"
                else "",
            )
        )
    )
    return {"pass": 0, "fail": 1, "blocked_external": 3}[status]
