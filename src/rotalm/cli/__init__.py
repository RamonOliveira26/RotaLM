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
    args = parser.parse_args(argv)
    if args.command == "model":
        from rotalm.model.registry import command

        return command(args.action, getattr(args, "local", None))
    if args.command == "doctor":
        from .doctor import doctor

        return doctor(args.json)
    parser.print_help()
    return 0
