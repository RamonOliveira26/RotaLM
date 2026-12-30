"""Inventário reproduzível dos locks. Avisos dos ativos efetivamente incorporados."""

from importlib.metadata import distributions
import json
import tomllib
from pathlib import Path
import argparse
from typing import Any


def inventory(root: Path, output: Path) -> None:
    web = root / "web"
    js = json.loads((web / "package-lock.json").read_text(encoding="utf-8"))["packages"]
    installed = {
        d.metadata["Name"].lower().replace("_", "-"): d
        for d in distributions()
        if d.metadata["Name"]
    }
    items: list[dict[str, Any]] = []
    notices = []
    for path, pkg in sorted(js.items()):
        if not path:
            continue
        items.append(
            dict(
                ecosystem="npm",
                name=path.split("node_modules/")[-1],
                version=pkg["version"],
                license=pkg.get("license"),
                source=pkg.get("resolved"),
                integrity=pkg.get("integrity"),
                dev=pkg.get("dev", False),
            )
        )
        if not pkg.get("dev"):
            notice = web / path / "LICENSE"
            if not notice.is_file():
                raise ValueError(f"Falta aviso de {path}")
            notices.append(
                path + " " + pkg["version"] + "\n" + notice.read_text(encoding="utf-8")
            )
    for p in tomllib.loads((root / "uv.lock").read_text(encoding="utf-8"))["package"]:
        if p["name"] == "rotalm":
            continue
        d = installed.get(p["name"])
        license_id = None
        if d and d.version == p["version"]:
            license_id = (
                d.metadata.get("License-Expression")
                or d.metadata.get("License", "").split("\n")[0][:120]
                or [
                    s
                    for s in d.metadata.get_all("Classifier", [])
                    if s.startswith("License ::")
                ]
            )
        items.append(
            dict(
                ecosystem="Python",
                name=p["name"],
                version=p["version"],
                license=license_id,
                source=p["source"],
                wheels=[w["hash"] for w in p.get("wheels", [])],
            )
        )
    output.mkdir(exist_ok=True, parents=True)
    (output / "components.json").write_bytes(
        json.dumps(items, sort_keys=True, indent=2).encode()
    )
    (output / "THIRD-PARTY.txt").write_bytes("\n\n".join(notices).encode())
    print(len(items), "componentes,", len(notices), "avisos web")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    inventory(Path(__file__).resolve().parents[1], parser.parse_args().output)
