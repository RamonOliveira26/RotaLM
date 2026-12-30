"""ZIP v1 de evidência. Nenhuma extração ou execução no verificador."""

from argparse import Namespace
import csv
from hashlib import sha256
from importlib.metadata import version
from io import BytesIO, StringIO
import json
from pathlib import Path
from typing import Any
from zipfile import BadZipFile, ZipFile, ZipInfo, ZIP_STORED
from rotalm.bench.protocol import Study
from rotalm.core.analysis import manifest
from rotalm.core.identity import canonical, revision
from rotalm.core.errors import DomainError
from rotalm.model.registry import state_root
from rotalm.storage.catalog import Catalog
from .render import collect, study_folder

LIMIT = 16 * 1024**2
PARTS = {
    "manifest.json",
    "policy.json",
    "observations.json",
    "summary.json",
    "events.json",
    "table.csv",
    "README.txt",
    "requirements.txt",
}
CHECK = "checksums.json"


def safe(value: object) -> str:
    s = str(value)
    return (
        "'" + s
        if s.lstrip().startswith(("=", "+", "-", "@"))
        or s.startswith(("\t", "\n", "\r"))
        else s
    )


def make(
    db: Catalog, key: str, other: str | None = None, details: bool = True
) -> bytes:
    data = collect(db, key, other, details)
    observations = data.pop("observations")
    policy: dict[str, Any] = {}
    if "campaign" in data:
        root = study_folder(db, data["campaign"])
        study = Study.model_validate(
            json.loads((root / "plan.json").read_bytes())["plan"]["study"]
        )
        if study.digest != data["plan"]:
            raise DomainError("INTEGRITY")
        families = sorted(set(study.families))
        cases = sorted(study.cases)
        policy = dict(
            settings=study.settings.model_dump(),
            primary=study.payload()["primary"],
            pairs=[
                dict(
                    id=p["id"],
                    cache=p["cache"],
                    rep=p["rep"],
                    family=families.index(p["family"]),
                    case=cases.index(p["case"]),
                    order=p["order"],
                )
                for p in study.pairs()
            ],
            plan=study.digest,
            stage=study.stage,
        )
    elif observations:
        for item, rid in zip(observations, [key, other]):
            if rid:
                m = manifest(db, rid)
                policy[item["arm"]] = {
                    k: m.get(k)
                    for k in (
                        "profile",
                        "revision",
                        "policy",
                        "mode",
                        "source",
                        "capacity",
                        "tau",
                        "precision",
                        "execution",
                        "max_new_tokens",
                        "sampling",
                        "device",
                    )
                }
    spreadsheet = StringIO(newline="")
    writer = csv.writer(spreadsheet)
    writer.writerow(["pair", "case", "arm", "cache", "metric", "value"])
    for r in observations:
        for name, x in sorted(r["metrics"].items()):
            writer.writerow(
                [
                    safe(v)
                    for v in (
                        r.get("pair", ""),
                        r["case"],
                        r["arm"],
                        r["cache"],
                        name,
                        x,
                    )
                ]
            )
    base = Path(__file__).resolve().parents[3]
    code = revision(base, {}) if (base / ".git").exists() else {"commit": None}
    model = "Modelo real" in data["origin"]
    info = dict(
        schema_version=1,
        kind=data["kind"],
        id=key,
        code=code,
        version=version("rotalm"),
        origin=data["origin"],
        rows=len(observations),
        requires_model=model,
        recompute=bool(observations),
        details=details,
    )
    files = {
        "manifest.json": canonical(info),
        "summary.json": canonical(data),
        "policy.json": canonical(policy),
        "observations.json": canonical(observations),
        "table.csv": spreadsheet.getvalue().encode(),
        "events.json": canonical(dict(failed=data["errors"], valid=len(observations))),
        "requirements.txt": (
            "\n".join(
                k + "==" + version(k)
                for k in ("rotalm", "numpy", "pydantic", "pyarrow", "reportlab")
            )
            + "\n"
        ).encode(),
        "README.txt": """RotaLM 1 | Execute rotalm verify-bundle ARQUIVO.zip antes de ler.
Para recalcular use observations.json e policy.json. Relacione pair e id.
Em cada janela, descarte pares incompletos registrando a perda. Calcule primeiro a média
de cada braço por caso. Ganho = 100*(A-B)/A quando A>0. Média por família, depois entre
famílias. Num par simples use B-A. Agregados individuais preservam os valores observados.
Regerar exige o protocolo original e os insumos locais. Para o controle use rotalm demo --offline.
Para Granite prepare com rotalm model prepare e confira com rotalm model verify.
Para E1 consulte a revisão em rotalm.data.e1. Para campanhas use rotalm bench run --config PLANO.
Sem textos, pesos ou mapeamento de famílias privadas. Integridade não comprova autoria.
""".encode(),
    }
    files[CHECK] = canonical({k: sha256(v).hexdigest() for k, v in files.items()})
    if sum(map(len, files.values())) > LIMIT - 4096:
        raise DomainError("RESOURCE")
    out = BytesIO()
    with ZipFile(out, "w") as archive:
        for name, blob in sorted(files.items()):
            entry = ZipInfo(name)
            entry.create_system = 3
            entry.external_attr = 0o100600 << 16
            archive.writestr(entry, blob)
    return out.getvalue()


def verify(blob: bytes) -> dict[str, Any]:
    if len(blob) > LIMIT:
        raise ValueError("Tamanho excedido")
    try:
        with ZipFile(BytesIO(blob)) as archive:
            names = archive.namelist()
            wanted = PARTS | {CHECK}
            if set(names) - wanted:
                raise ValueError("Caminho inesperado")
            if wanted - set(names):
                raise ValueError("Ausente " + sorted(wanted - set(names))[0])
            if len(names) != len(wanted):
                raise ValueError("Nome repetido")
            if sum(i.file_size for i in archive.infolist()) > LIMIT:
                raise ValueError("Tamanho excedido")
            files = {}
            for item in archive.infolist():
                if (
                    item.orig_filename != item.filename
                    or item.flag_bits
                    or item.compress_type != ZIP_STORED
                    or item.file_size != item.compress_size
                    or (item.external_attr >> 28) not in (0, 8)
                ):
                    raise ValueError("Entrada incompatível")
                files[item.filename] = archive.read(item)
        hashes = json.loads(files[CHECK])
        if not isinstance(hashes, dict) or set(hashes) != PARTS:
            raise ValueError("Índice inválido")
        for k in sorted(PARTS):
            if sha256(files[k]).hexdigest() != hashes[k]:
                raise ValueError("Divergência em " + k)
        info = json.loads(files["manifest.json"])
        rows = json.loads(files["observations.json"])
        if (
            not isinstance(info, dict)
            or info.get("schema_version") != 1
            or not isinstance(rows, list)
            or len(rows) != info.get("rows")
        ):
            raise ValueError("Versão ou contagem incompatível")
        return dict(
            verified=True,
            files=len(files),
            rows=len(rows),
            requires_model=info.get("requires_model") is True,
            recompute=bool(rows),
            compatible=info.get("version") == version("rotalm"),
        )
    except (
        OSError,
        BadZipFile,
        RuntimeError,
        NotImplementedError,
        UnicodeError,
        RecursionError,
        json.JSONDecodeError,
        KeyError,
        TypeError,
    ) as e:
        raise ValueError("Pacote inválido") from e


def command(args: Namespace) -> int:
    try:
        if args.command == "export":
            blob = make(
                Catalog(state_root().parent), args.id, args.against, not args.compact
            )
            result = verify(blob)
            with Path(args.output or f"rotalm-{args.id}.zip").open("xb") as f:
                f.write(blob)
        else:
            with Path(args.path).open("rb") as f:
                result = verify(f.read(LIMIT + 1))
        print(json.dumps(result))
        return 0
    except ValueError as e:
        print(
            str(e)
            if args.command == "verify-bundle" and type(e) is ValueError
            else "Dados inválidos"
        )
        return 2
    except (OSError, DomainError, TypeError, KeyError):
        print("Confira o arquivo local ou a execução.")
        return 2
