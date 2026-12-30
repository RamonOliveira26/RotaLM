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
    args = parser.parse_args(argv)
    if args.command == "doctor":
        from .doctor import doctor

        return doctor(args.json)
    parser.print_help()
    return 0
