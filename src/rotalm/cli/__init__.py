"""Entrada de linha de comando, sem inicialização de backends."""

from argparse import ArgumentParser
from collections.abc import Sequence
from importlib.metadata import version


def main(argv: Sequence[str] | None = None) -> int:
    parser = ArgumentParser(
        prog="rotalm", description="Estudo local de especialistas MoE"
    )
    parser.add_argument(
        "--version", action="version", version=f"rotalm {version('rotalm')}"
    )
    commands = parser.add_subparsers(dest="command")
    check = commands.add_parser("doctor", help="Diagnóstico local sem pesos")
    check.add_argument("--json", action="store_true")
    model = commands.add_parser("model", help="Gerenciar snapshots locais")
    actions = model.add_subparsers(dest="action", required=True)
    for name in ("prepare", "verify", "list"):
        action = actions.add_parser(name)
        action.add_argument("--profile", choices=["granite-cpu"], default="granite-cpu")
        if name == "prepare":
            action.add_argument("--local", help="Pasta local ou cache do modelo")
    from rotalm.model.tokenize import EXAMPLES, preview

    tokens = commands.add_parser(
        "tokenize", help="Conferir tokens de um exemplo público"
    )
    tokens.add_argument("--example", required=True, choices=sorted(EXAMPLES))
    tokens.add_argument("--max-new-tokens", type=int, default=16)
    tokens.add_argument("--truncate", action="store_true")
    for name in ("generate", "trace"):
        gen = commands.add_parser(
            name,
            help="Geração local"
            if name == "generate"
            else "Geração com registro de rotas",
        )
        gen.add_argument("--profile", choices=["granite-cpu", "mini"], required=True)
        gen.add_argument("--policy", choices=["native"], default="native")
        gen.add_argument("--json", action="store_true")
        gen.add_argument("--truncate", action="store_true")
        gen.add_argument("--max-new-tokens", type=int, default=16)
        inputs = gen.add_mutually_exclusive_group()
        inputs.add_argument("--example", choices=sorted(EXAMPLES))
        inputs.add_argument("--file")
        inputs.add_argument("--stdin", action="store_true")
    for name in ("demo", "replay", "inspect", "import-trace"):
        sub = commands.add_parser(name)
        sub.add_argument("--json", action="store_true")
        if name == "demo":
            sub.add_argument("--offline", action="store_true", required=True)
        elif name == "inspect":
            sub.add_argument("id")
        elif name == "replay":
            sub.add_argument("--config", required=True)
            sub.add_argument("--check", action="store_true")
        else:
            sub.add_argument("path")
            sub.add_argument("--layers", type=int, required=True)
            sub.add_argument("--experts", type=int, required=True)
            sub.add_argument("--unweighted", action="store_true")
    bench = commands.add_parser("bench", help="Campanhas locais")
    studies = bench.add_subparsers(dest="study", required=True)
    plan = studies.add_parser("plan", help="Prévia do protocolo")
    plan.add_argument("--config", required=True)
    run = studies.add_parser("run", help="Executar ou retomar por ID")
    run.add_argument("--config", required=True)
    run.add_argument("--resume")
    catalog = commands.add_parser("catalog", help="Recursos cadastrados e capacidades")
    catalog.add_argument("--register-e1", metavar="PARQUET")
    compare = commands.add_parser("compare", help="Diferenças B menos A")
    compare.add_argument("left")
    compare.add_argument("right")
    compare.add_argument("--exploratory", action="store_true")
    cancel = commands.add_parser("cancel", help="Cancelar trabalho na fila local")
    cancel.add_argument("id")
    local = commands.add_parser("serve", help="Servidor privado local")
    local.add_argument("--host", default="127.0.0.1", choices=["127.0.0.1"])
    local.add_argument("--port", type=int, default=8765)
    local.add_argument("--open", action="store_true")
    commands.add_parser("inventory")
    discard = commands.add_parser("discard")
    discard.add_argument("run")
    discard.add_argument("key")
    discard.add_argument(
        "--action", choices=["preview", "trash", "restore", "purge"], default="preview"
    )
    discard.add_argument("--confirm", default="")
    report = commands.add_parser("report")
    report.add_argument("id")
    report.add_argument("--against")
    report.add_argument("--compact", action="store_true")
    report.add_argument(
        "--format", choices=["html", "json", "md", "pdf"], default="html"
    )
    report.add_argument("--output")
    bundle = commands.add_parser("export")
    bundle.add_argument("id")
    bundle.add_argument("--against")
    bundle.add_argument("--output")
    bundle.add_argument("--compact", action="store_true")
    commands.add_parser("verify-bundle").add_argument("path")
    review = commands.add_parser("review-create")
    review.add_argument("task")
    review.add_argument("responses")
    review.add_argument("--public", action="store_true", required=True)
    literature = commands.add_parser("literature")
    literature.add_argument("--run")
    literature.add_argument("--slots", nargs="+", type=int, default=[2, 3])
    commands.add_parser(
        "verify", help="Verificar controle e capacidade local"
    ).add_argument("--profile", choices=["offline", "cpu", "cuda"], required=True)
    args = parser.parse_args(argv)
    if args.command == "verify":
        from rotalm.cli.verify import command as verify_command

        return verify_command(args.profile)
    if args.command == "literature":
        from rotalm.policy.least_stale import command as literature_command

        return literature_command(args)
    if args.command == "review-create":
        from rotalm.reports.review import command as create_review

        return create_review(args)
    if args.command in ("export", "verify-bundle"):
        from rotalm.reports.bundle import command as bundle_command

        return bundle_command(args)
    if args.command == "report":
        from rotalm.reports.render import command as render_report

        return render_report(args)
    if args.command in ("inventory", "discard"):
        from rotalm.storage.inventory import command as inventory_command

        return inventory_command(args)
    if args.command == "catalog":
        from rotalm.core.resources import command as catalog_command

        return catalog_command(args.register_e1)
    if args.command in ("compare", "cancel"):
        from .analysis import command as analyze

        return analyze(args)
    if args.command == "serve":
        from rotalm.api.app import serve

        return serve(args.host, args.port, args.open)
    if args.command == "bench":
        from pathlib import Path
        from rotalm.bench.protocol import preview as preview_plan

        if args.study == "run":
            from rotalm.bench.runner import command as run_study

            return run_study(Path(args.config), args.resume)
        return preview_plan(Path(args.config))
    if args.command in ("demo", "replay", "inspect", "import-trace"):
        from .replay import replay

        return replay(args)
    if args.command in ("generate", "trace"):
        from .generate import generate

        return generate(args)
    if args.command == "tokenize":
        return preview(args.example, args.max_new_tokens, args.truncate)
    if args.command == "model":
        from rotalm.model.registry import command

        return command(args.action, getattr(args, "local", None))
    if args.command == "doctor":
        from .doctor import doctor

        return doctor(args.json)
    parser.print_help()
    return 0
