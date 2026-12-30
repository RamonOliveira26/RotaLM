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
    parser.parse_args(argv)
    parser.print_help()
    return 0
