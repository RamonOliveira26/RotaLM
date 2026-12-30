"""Inventário do HEAD e verificação de marcadores sem reescrever o Git."""

import argparse
from pathlib import Path
import subprocess
from hashlib import sha256
import json
import re


def git(*args: str) -> str:
    return subprocess.check_output(["git", *args], encoding="utf-8").strip()


def history(n: int) -> list[dict[str, str]]:
    rows = git("log", "--reverse", "--format=%H %s").splitlines()
    if len(rows) != n:
        raise ValueError("Contagem de commits")
    entries = []
    for i, row in enumerate(rows, 1):
        key, title = row.split(" ", 1)
        if not re.fullmatch(r"\w+\(rotalm\): \[RLM-" + f"{i:03}" + r"\] .+", title):
            raise ValueError("Marcador inesperado")
        path = f"docs/execucao/{i:03}.md"
        if "**pass**" not in Path(path).read_text(encoding="utf-8"):
            raise ValueError(path)
        entries.append(dict(sha=key, title=title, evidence=path))
    evidence = git("ls-files", "docs/execucao/*.md").splitlines()
    if sorted(evidence) != sorted(e["evidence"] for e in entries):
        raise ValueError("Contagem de evidências")
    touched = git(
        "log", "--reverse", "--format=commit-%H", "--name-only", "--", "docs/execucao"
    ).split("commit-")[1:]
    if len(touched) != n or any(
        block.split() != [e["sha"], e["evidence"]]
        for block, e in zip(touched, entries, strict=True)
    ):
        raise ValueError("Evidência fora da etapa")
    return entries


def finalize(folder: Path) -> None:
    entries = history(96)
    if (
        git("status", "--porcelain")
        or git("rev-parse", "origin/main") != entries[-1]["sha"]
    ):
        raise ValueError("Revisão divergente")
    matrix = json.loads((folder / "verification/matrix.json").read_text())
    acceptance = json.loads((folder / "acceptance.json").read_text())
    (wheel,) = (folder / "kit").glob("rotalm*.whl")
    if (
        matrix["profiles"]["offline"] != "pass"
        or acceptance["offline"] != "pass"
        or matrix["wheel"] != sha256(wheel.read_bytes()).hexdigest()
    ):
        raise ValueError("Bloqueado")
    kit = folder / "kit"
    info = json.loads((kit / "kit.json").read_text())
    key = (
        info["version"]
        + "-"
        + info["profile"]
        + "-"
        + sha256((kit / "kit.json").read_bytes()).hexdigest()[:12]
    )
    if key != acceptance["installed_key"] or info["profile"] != "offline":
        raise ValueError("Instalação divergente")
    if {
        p.relative_to(kit).as_posix(): sha256(p.read_bytes()).hexdigest()
        for p in kit.rglob("*")
        if p.is_file() and p.name != "kit.json"
    } != info["files"]:
        raise ValueError("Kit alterado")
    manual = folder / "MANUAL.md"
    manual.write_bytes(
        (
            Path("README.md").read_text(encoding="utf-8").split("## Desenvolvimento")[0]
            + "\n"
            + Path("docs/operacao/manutencao.md").read_text(encoding="utf-8")
            + "\n"
            + Path("docs/operacao/banca.md").read_text(encoding="utf-8")
        )
        .replace(
            "](docs/",
            "](https://github.com/RamonOliveira26/RotaLM/blob/"
            + entries[-1]["sha"]
            + "/docs/",
        )
        .replace(
            "](privacidade.md)",
            "](https://github.com/RamonOliveira26/RotaLM/blob/"
            + entries[-1]["sha"]
            + "/docs/operacao/privacidade.md)",
        )
        .replace(
            "](instalacao.md)",
            "](https://github.com/RamonOliveira26/RotaLM/blob/"
            + entries[-1]["sha"]
            + "/docs/operacao/instalacao.md)",
        )
        .replace(
            "](manutencao.md)",
            "](https://github.com/RamonOliveira26/RotaLM/blob/"
            + entries[-1]["sha"]
            + "/docs/operacao/manutencao.md)",
        )
        .replace(
            "](../pesquisa/",
            "](https://github.com/RamonOliveira26/RotaLM/blob/"
            + entries[-1]["sha"]
            + "/docs/pesquisa/",
        )
        .encode()
    )
    (folder / "history.json").write_text(
        json.dumps(entries, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    outcome = dict(
        revision=entries[-1]["sha"],
        version=acceptance["version"],
        matrix=matrix,
        acceptance=acceptance,
        status=dict(
            demo_ready="pass",
            cpu_ready="blocked_external",
            cuda_ready="blocked_external",
            research_ready="blocked_external",
            experimental_selection="synthetic_only",
        ),
    )
    (folder / "final.json").write_text(json.dumps(outcome, indent=2))
    targets = [
        manual,
        *sorted(p for p in (folder / "kit").rglob("*") if p.is_file()),
        folder / "history.json",
        folder / "final.json",
        folder / "acceptance.json",
        folder / "verification/matrix.json",
    ]
    checks = {
        p.relative_to(folder).as_posix(): sha256(p.read_bytes()).hexdigest()
        for p in targets
    }
    (folder / "SHA256SUMS").write_bytes(
        "".join(f"{value}  {p}\n" for p, value in checks.items()).encode()
    )
    print("Arquivos verificados", len(checks), matrix["wheel"])


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--final", type=Path)
    args = ap.parse_args()
    if args.final:
        finalize(args.final)
    else:
        print("Marcadores confirmados", len(history(95)))
