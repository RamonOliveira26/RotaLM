"""Um quadro único para CLI, interface e auditoria."""

from pathlib import Path
from argparse import Namespace
from typing import Any
from html import escape
import json
import re
from rotalm.core.analysis import compare, summarize
from rotalm.core.errors import DomainError
from rotalm.core.identity import canonical
from rotalm.storage.catalog import Catalog
from rotalm.bench.protocol import Study
from rotalm.bench.runner import results
from rotalm.bench.audit import audit

Row = dict[str, Any]
Table = tuple[str, list[str], list[list[str]]]
NAMES = {
    "synthetic": "Exemplo sintético",
    "live_model": "Modelo real",
    "public_trace": "Replay público",
    "local_trace": "Replay local",
    "import": "Replay local",
}


def label(source: str, mode: str) -> str:
    return (
        NAMES.get(source, "Origem desconhecida")
        + " / "
        + {
            "simulation": "simulação",
            "instrumented": "instrumentado",
            "timed": "cronometrado",
        }.get(mode, "modo pendente")
    )


def study_folder(db: Catalog, key: str) -> Path:
    folder = db.root / "campaigns" / key
    if not re.fullmatch("[0-9a-f]{32}", key) or folder.resolve() != folder:
        raise DomainError("CONFIG")
    return folder


def collect(
    db: Catalog, key: str, other: str | None = None, details: bool = True
) -> Row:
    root = study_folder(db, key)
    kind = "Par" if other else "Execução"
    data: Row = dict(
        version=1,
        id=key,
        kind=kind,
        objective="Comparar custos e qualidade sob o mesmo orçamento."
        if other
        else "Descrever o custo observado e suas limitações.",
        observations=[],
        differences={},
        negative=[],
        errors=[],
        environment=[],
        uncertainty="Sem intervalo para uma observação isolada.",
        limitation="Ausência de medida não equivale a zero. Sem atribuição causal.",
        sensors="Energia indisponível sem leitura do sensor.",
        origin="Sem observações",
    )
    params: Row = {}
    if not root.is_dir():
        with db.connect() as con:
            state = db._state(con, key)
        if state != "succeeded":
            data["errors"] = [state]
            return data
        a = summarize(db, key)
        params = a.parameters
        if params.get("campaign"):
            root = study_folder(db, params["campaign"])
        else:
            group = [a]
            if other:
                b = summarize(db, other)
                diff = compare(a, b)
                data.update(right=other, differences=diff.differences)
                group.append(b)
                for k, d in diff.differences.items():
                    if (
                        k in ("loads", "tpot_ns", "latency_ns", "read_bytes", "ttft_ns")
                        and (d["delta"] or 0) > 0
                    ):
                        data["negative"].append([k, "custo maior", str(d["delta"])])
            data["origin"] = label(params["source"], params["mode"])
            for arm, s in zip("AB", group):
                p = s.parameters
                data["environment"].append(
                    [
                        arm,
                        str(p["profile"] or "-"),
                        str(p["device"] or "-"),
                        str(p["precision"] or "-"),
                        str(p["revision"] or "-"),
                    ]
                )
                data["observations"].append(
                    dict(
                        arm=arm,
                        case=(
                            p["example"]
                            if details and p["example"] in ("python-pt", "email-pt")
                            else None
                        )
                        or "agregado",
                        cache="única",
                        policy=p["policy"],
                        capacity=p["capacity"],
                        metrics={k: v for k, v in s.metrics.items() if v is not None},
                    )
                )
                if s.metrics.get("energy_j") is not None:
                    data["sensors"] = "Energia em J quando disponível."
            return data
    if other:
        raise DomainError("CONFIG")
    for file in root.iterdir():
        if file.is_symlink() or file.resolve() != file:
            raise DomainError("INTEGRITY")
    study = Study.model_validate(
        json.loads((root / "plan.json").read_bytes())["plan"]["study"]
    )
    if params and params.get("sha256") != study.digest:
        raise DomainError("INTEGRITY")
    report = audit(root)
    settings = study.settings
    plan = study.payload()
    data.update(
        kind="Campanha",
        campaign=root.name,
        plan=study.digest,
        origin=label(settings.source, settings.mode),
        objective=f"{plan['hypothesis']} · {plan['primary']} por família. A usa LRU integral e B usa {settings.policy} / {settings.execution}.",
        environment=[
            ["AB", plan["model"], settings.device, settings.precision, study.stage]
        ],
        uncertainty="Intervalos por família e estrato quando estimáveis.",
        effects={
            k: dict(
                reason=v["reason"],
                metrics={
                    n: v["metrics"][n]
                    for n in ("families", "pairs", "missing", "gain_pct")
                },
            )
            for k, v in report["results"].items()
        },
        errors=report["failures"],
    )
    for cache, v in report["results"].items():
        gain = v["metrics"]["gain_pct"] or {}
        if (gain.get("mean") or 0) < 0:
            data["negative"].append([cache, "ganho negativo (%)", str(gain["mean"])])
    for r in results(root, study):
        if r["status"] != "pass":
            continue
        o = r["observation"]
        p = r["pair"]
        metrics = {
            k: o["timing"].get(k)
            for k in ("total_ns", "ttft_ns", "tpot_ns", "engine_ttft_ns")
        }
        metrics.update(
            {k: o.get(k) for k in ("hits", "quality", "peak_bytes", "executed_pairs")}
        )
        metrics.update(
            {
                k: (o.get("transfers") or {}).get(k)
                for k in ("loads", "estimated_bytes", "transferred_bytes")
            }
        )
        data["observations"].append(
            dict(
                pair=p["id"],
                arm=r["arm"],
                case=p["case"]
                if details and p["case"] in ("email-pt", "python-pt")
                else "agregado",
                cache=p["cache"],
                policy=settings.policy if r["arm"] == "B" else "lru",
                capacity=settings.capacity,
                metrics={
                    k: x for k, x in metrics.items() if isinstance(x, (float, int))
                },
            )
        )
    return data


def tables(data: Row) -> list[Table]:
    values = []
    for r in data["observations"]:
        for k, x in r["metrics"].items():
            values.append(
                [
                    r["arm"],
                    r["case"],
                    r["cache"],
                    str(r["policy"] or "-"),
                    str(r["capacity"] or "-"),
                    k,
                    str(x),
                ]
            )
    effects = []
    for key, v in data.get("effects", {}).items():
        stats = v["metrics"]
        gain = stats["gain_pct"] or {}
        effects.append(
            [
                key,
                str(stats["families"]),
                str(gain.get("mean", "-")),
                str(gain.get("ci") or "-"),
                str(v["reason"]),
            ]
        )
    return [
        (
            "Ambiente e proveniência",
            ["Braço", "Modelo", "Dispositivo", "Precisão", "Revisão ou fase"],
            data["environment"],
        ),
        (
            "Observações",
            ["Braço", "Tarefa", "Janela", "Política", "Vagas", "Métrica", "Valor"],
            values,
        ),
        (
            "Diferenças B menos A",
            ["Métrica", "Diferença", "Variação (%)"],
            [
                [
                    k,
                    str(v["delta"]),
                    str(v["percent"]) if v["percent"] is not None else "-",
                ]
                for k, v in data["differences"].items()
            ],
        ),
        (
            "Incerteza",
            ["Janela", "Famílias", "Ganho (%)", "IC 95%", "Decisão"],
            effects,
        ),
        ("Resultados negativos", ["Indicador", "Achado", "Valor"], data["negative"]),
        ("Falhas", ["Estado ou tentativa"], [[str(e)] for e in data["errors"]]),
    ]


def charts(data: Row) -> list[Table]:
    costs: list[list[str]] = []
    latency: list[list[str]] = []
    initial: list[list[str]] = []
    for r in data["observations"]:
        m = r["metrics"]
        name = f"{r['case']} / {r['arm']}"
        cost = m.get("total_ns", m.get("latency_ns"))
        if cost is not None:
            latency.append([name, str(cost)])
            if m.get("quality") is not None:
                costs.append([name, str(cost), str(m["quality"])])
        start = m.get("ttft_ns", m.get("engine_ttft_ns"))
        if start is not None:
            initial.append([r["cache"] + " / " + name, str(start)])
    return [
        ("Custo e qualidade", ["Tarefa", "Custo (ns)", "Qualidade (pontos)"], costs),
        ("Latência por tarefa", ["Tarefa", "Tempo (ns)"], latency),
        ("Primeiro token por janela", ["Janela", "TTFT (ns)"], initial),
    ]


def introduction(d: Row) -> list[str]:
    return [
        d["objective"],
        "ID " + d["id"] + (" / " + d["right"] if "right" in d else ""),
        *(["Plano " + d["plan"]] if "plan" in d else []),
        d["sensors"],
        d["uncertainty"],
        d["limitation"],
    ]


def graph(t: Table) -> str:
    title, axes, rows = t
    if not rows:
        return ""
    points = []
    xs = [float(r[1]) for r in rows]
    ys = (
        [float(r[2]) for r in rows] if len(axes) == 3 else list(range(1, len(rows) + 1))
    )
    xmax, ymax = max(xs) or 1, max(ys) or 1
    for x, y in zip(xs, ys):
        points.append(
            f'<circle cx="{50 + 455 * x / xmax:.1f}" cy="{190 - 165 * y / ymax:.1f}" r="4"/>'
        )
    return f'<svg viewBox="0 0 550 240" role="img" aria-label="{title}, dados na tabela seguinte"><path d="M50 15V190H515" fill="none" stroke="#123f39"/><g fill="#126854">{"".join(points)}</g><text x="55" y="15">{axes[2] if len(axes) == 3 else "Ordem na tabela"} até {max(ys):g}</text><text x="48" y="215">0</text><text x="165" y="215">{axes[1]} até {max(xs):g}</text></svg>'


def render(data: Row, fmt: str) -> bytes:
    if fmt == "json":
        return canonical(data)
    if fmt == "pdf":
        from .printout import pdf

        return pdf(data)
    if fmt not in ("md", "html"):
        raise DomainError("CONFIG")
    html = fmt == "html"
    title = data["kind"] + " | " + data["origin"]
    parts = [
        '<!doctype html><html lang="pt-BR"><meta charset="utf-8"><title>RotaLM</title><style>body{font:16px/1.5 system-ui;color:#163a32;margin:4%;max-width:1050px;overflow-wrap:anywhere}table{border-collapse:collapse;width:100%}th,td{text-align:left;padding:.45em;border-bottom:1px solid #b6cfc6}th{background:#e4f4ef}svg{max-width:620px;width:100%}h2{break-after:avoid}tr{break-inside:avoid}</style><main><h1>'
        + escape(title)
        + "</h1>"
        if html
        else "# " + escape(title)
    ]
    for line in introduction(data):
        parts.append("<p>" + escape(line) + "</p>" if html else escape(line))
    for i, t in enumerate(tables(data) + charts(data)):
        name, keys, rows = t
        parts.append("<h2>" + name + "</h2>" if html else "## " + name)
        if not rows:
            parts.append("Sem registros disponíveis.")
            continue
        if html:
            if i >= 6:
                parts.append(graph(t))
            parts.append(
                "<table><thead><tr>"
                + "".join('<th scope="col">' + k + "</th>" for k in keys)
                + "</tr></thead><tbody>"
            )
            parts.extend(
                "<tr>" + "".join("<td>" + escape(c) + "</td>" for c in r) + "</tr>"
                for r in rows
            )
            parts.append("</tbody></table>")
        else:
            parts.append(
                "\n".join(
                    "| "
                    + " | ".join(escape(c).replace("|", "&#124;") for c in r)
                    + " |"
                    for r in [keys, ["---"] * len(keys), *rows]
                )
            )
    parts.append(
        "<h2>Revisão humana</h2><p>Avaliador, parecer e data __________________</p></main></html>"
        if html
        else "## Revisão humana\n\nAvaliador, parecer e data __________________"
    )
    return "\n\n".join(parts).encode()


def command(args: Namespace) -> int:
    from rotalm.model.registry import state_root

    try:
        data = collect(
            Catalog(state_root().parent), args.id, args.against, not args.compact
        )
        binary = render(data, args.format)
        with Path(args.output or f"rotalm-{args.id}.{args.format}").open(
            "xb"
        ) as stream:
            stream.write(binary)
        return 0
    except (DomainError, ValueError, OSError, KeyError, TypeError):
        print("Relatório indisponível. Confira o ID e escolha um destino novo.")
        return 2
