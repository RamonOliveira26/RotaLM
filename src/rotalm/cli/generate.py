from argparse import Namespace
from importlib.metadata import version
from pathlib import Path
import json
import sys
from typing import Any
from rotalm.core.errors import DomainError
from rotalm.core.generation import Generate, generate as generate_local
from rotalm.model.tokenize import EXAMPLES, local_tokenizer
from rotalm.model.registry import state_root
from rotalm.runtime.native import Native
from rotalm.storage.catalog import Catalog


def prompt(args: Namespace) -> str:
    if args.example:
        return EXAMPLES[args.example]
    if args.file:
        with Path(args.file).open(encoding="utf-8") as stream:
            value = stream.read(65537)
    elif args.stdin:
        value = sys.stdin.read(65537)
    else:
        raise DomainError("CONFIG")
    if not value.strip() or len(value) > 65536:
        raise DomainError("CONFIG")
    return value


def perform(args: Namespace, db: Catalog, run: str) -> dict[str, Any]:
    try:
        text = (
            prompt(args)
            if args.profile != "mini" or args.file or args.stdin or args.example
            else None
        )
    except (OSError, ValueError, DomainError):
        db.transition(run, "blocked", "config")
        raise DomainError("CONFIG") from None
    if args.profile == "mini" and not args.json:
        print("Controle sintético sem capacidade linguística. IDs gerados", flush=True)

    def emit(fragment: str) -> None:
        if not args.json:
            print(fragment, end="", flush=True)

    result = generate_local(
        Generate(
            args.profile,
            args.max_new_tokens,
            text,
            args.example,
            args.truncate,
            args.command == "trace",
        ),
        db,
        run,
        emit,
        factory=Native,
        tokenizer_factory=local_tokenizer,
        software=version,
    )
    if not args.json:
        print(flush=True)
    return result


def generate(args: Namespace) -> int:
    db = Catalog(state_root().parent)
    run = db.create()
    try:
        result = perform(args, db, run)
    except DomainError as exc:
        print(json.dumps({"run_id": run, **exc.public()}), file=sys.stderr)
        return exc.status
    if args.json:
        print(json.dumps(result))
    else:
        print(
            f"Execução {run} | {result['stop']} | {result['output_count']} tokens | {result['routes']} rotas"
        )
        if result["removed_chars"]:
            print(f"Caracteres removidos da entrada: {result['removed_chars']}")
    return 0
