"""Jornada local de referência no processo da CLI."""

from argparse import Namespace
from contextlib import nullcontext
from dataclasses import asdict
from importlib.metadata import version
import json
from pathlib import Path
import sys
from typing import Any

from rotalm.core.errors import DomainError
from rotalm.core.identity import canonical
from rotalm.model.backend import GenerationRequest
from rotalm.model.miniature import INPUT
from rotalm.model.registry import REVISION, state_root
from rotalm.model.tokenize import encode, local_tokenizer, EXAMPLES
from rotalm.runtime.native import Native, Decoder
from rotalm.runtime.trace import Route, observe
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
    synthetic = args.profile == "mini"
    engine = Native(miniature=synthetic)
    decoder = None
    removed = 0
    tracing = args.command == "trace"
    artifacts: list[str] = []
    count = 0
    ids: list[int] = []
    reason = None
    db.transition(run, "preparing")

    def sink(block: tuple[Route, ...]) -> None:
        nonlocal count
        data = b"".join(canonical(asdict(row)) + b"\n" for row in block)
        artifacts.append(db.publish(run, data))
        count += len(block)

    try:
        if synthetic:
            if args.example or args.file or args.stdin:
                raise DomainError("CONFIG")
            tokens: tuple[int, ...] = INPUT
        else:
            if not (state_root() / REVISION / "manifest.json").is_file():
                raise DomainError("MODEL")
            value = prompt(args)
            tokenizer = local_tokenizer()
            encoding = encode(
                tokenizer, value, output=args.max_new_tokens, truncate=args.truncate
            )
            tokens = encoding.tokens
            removed = encoding.removed_chars
            decoder = Decoder(tokenizer)
        request = GenerationRequest(tokens, args.max_new_tokens)
        engine.open()
        db.transition(run, "running")
        if synthetic and not args.json:
            print(
                "Controle sintético sem capacidade linguística. IDs gerados", flush=True
            )
        observer = observe(engine.model, sink) if tracing else nullcontext()
        with observer:
            for event in engine.stream(request):
                reason = event.reason
                if event.token is None:
                    raise KeyboardInterrupt()
                ids.append(event.token)
                fragment = (
                    decoder.push(event.token, reason is not None)
                    if decoder
                    else f"{event.token} "
                )
                if not args.json:
                    print(fragment, end="", flush=True)
        if not args.json:
            print(flush=True)
        if (
            tracing
            and engine.spec
            and count != (len(tokens) + len(ids) - 1) * len(engine.spec.layers)
        ):
            raise DomainError("INTEGRITY")
        db.transition(run, "finalizing")
        report = {
            "schema_version": 1,
            "run_id": run,
            "profile": args.profile,
            "source": "synthetic" if synthetic else "live_model",
            "policy": "native",
            "mode": "instrumented",
            "revision": engine.spec.revision if engine.spec else None,
            "software": {
                name: version(name) for name in ("rotalm", "transformers", "torch")
            },
            "max_new_tokens": args.max_new_tokens,
            "sampling": "greedy",
            "precision": "fp32",
            "device": "cpu",
            "use_cache": True,
            "input_count": len(tokens),
            "output_count": len(ids),
            "routes": count,
            "stop": reason,
            "removed_chars": removed,
            "example": args.example,
            "route_artifacts": artifacts,
            "status": "succeeded",
        }
        manifest = db.publish(run, canonical(report))
        db.transition(run, "succeeded")
        return {
            **report,
            "manifest": manifest,
            "tokens": ids,
            "text": decoder.text if decoder else None,
        }
    except (KeyboardInterrupt, BrokenPipeError):
        engine.cancel()
        db.transition(run, "cancel_requested", "user")
        db.transition(run, "cancelled")
        raise DomainError("CANCEL") from None
    except Exception as exc:
        error = (
            exc
            if isinstance(exc, DomainError)
            else DomainError(
                "RESOURCE"
                if isinstance(exc, (OSError, ImportError, MemoryError))
                else "INTERNAL",
                private=exc,
            )
        )
        db.transition(run, "failed", "internal")
        raise error from None
    finally:
        engine.close()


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
