import platform
import os
import psutil
from tempfile import TemporaryDirectory
from time import monotonic_ns
from itertools import batched
from pathlib import Path
from contextlib import nullcontext
from dataclasses import asdict
from importlib.metadata import version
from typing import Any

from rotalm.core.errors import DomainError
from rotalm.core.identity import canonical, fingerprint
from rotalm.model.backend import GenerationRequest
from rotalm.model.miniature import INPUT
from rotalm.model.registry import REVISION, state_root
from rotalm.model.tokenize import encode, local_tokenizer
from rotalm.runtime.native import Native, Decoder
from rotalm.runtime.trace import Route, observe
from rotalm.storage.catalog import Catalog


from dataclasses import dataclass
from collections.abc import Callable


@dataclass(frozen=True)
class Generate:
    profile: str
    max_new_tokens: int
    text: str | None = None
    example: str | None = None
    truncate: bool = False
    trace: bool = False
    policy: str = "native"
    capacity: int | None = None
    tau: float = 1.0


def generate(
    args: Generate,
    db: Catalog,
    run: str,
    emit: Callable[[str], None],
    *,
    managed: bool = False,
    produced: Callable[[str, int], None] | None = None,
    cancelled: Callable[[], bool] = lambda: False,
    factory: Callable[..., Native] = Native,
    tokenizer_factory: Callable[[], Any] = local_tokenizer,
    software: Callable[[str], str] = version,
) -> dict[str, Any]:
    synthetic = args.profile == "mini"
    start = monotonic_ns()
    instants: list[int] = []
    paged = args.policy != "native"
    staged: list[Route] = []
    temp = TemporaryDirectory() if paged else None
    engine = factory(miniature=synthetic)
    decoder = None
    removed = 0
    tracing = args.trace
    artifacts: list[str] = []
    count = 0
    ids: list[int] = []
    reason = None
    if not managed:
        db.transition(run, "preparing")

    def check_cancel() -> None:
        if cancelled():
            raise KeyboardInterrupt()

    def sink(block: tuple[Route, ...]) -> None:
        nonlocal count
        check_cancel()
        if paged:
            staged.extend(block)
            count += len(block)
            return
        data = b"".join(canonical(asdict(row)) + b"\n" for row in block)
        artifacts.append(db.publish(run, data))
        count += len(block)

    try:
        if (
            args.profile not in ("mini", "granite-cpu")
            or not 1 <= args.max_new_tokens <= 4096
        ):
            raise DomainError("CONFIG")
        if synthetic:
            if args.example or args.text is not None:
                raise DomainError("CONFIG")
            tokens: tuple[int, ...] = INPUT
        else:
            if not (state_root() / REVISION / "manifest.json").is_file():
                raise DomainError("MODEL")
            value = args.text
            if not value or not value.strip() or len(value) > 65536:
                raise DomainError("CONFIG")
            tokenizer = tokenizer_factory()
            encoding = encode(
                tokenizer,
                value,
                output=args.max_new_tokens,
                truncate=args.truncate,
                context=512 if managed else 4096,
            )
            tokens = encoding.tokens
            removed = encoding.removed_chars
            decoder = Decoder(tokenizer)
        if temp:
            from rotalm.core.lab import provision

            engine = provision(args, Path(temp.name))
        request = GenerationRequest(
            tokens, args.max_new_tokens, dispatch=paged, selection=args.tau < 1
        )
        check_cancel()
        engine.open()
        if paged:
            from rotalm.core.lab import attach

            attach(engine, args)
        check_cancel()
        if not managed:
            db.transition(run, "running")
        if managed:
            for layer in engine.model.model.layers:
                layer.register_forward_pre_hook(lambda *args: check_cancel())
        observer = observe(engine.model, sink) if tracing else nullcontext()
        with observer:
            for event in engine.stream(request):
                instant = monotonic_ns()
                check_cancel()
                reason = event.reason
                if event.token is None:
                    raise KeyboardInterrupt()
                ids.append(event.token)
                instants.append(instant)
                fragment = (
                    decoder.push(event.token, reason is not None)
                    if decoder
                    else f"{event.token} "
                )
                emit(fragment)
                if produced:
                    produced(fragment, instant)
        if (
            tracing
            and engine.spec
            and count != (len(tokens) + len(ids) - 1) * len(engine.spec.layers)
        ):
            raise DomainError("INTEGRITY")
        if not managed:
            db.transition(run, "finalizing")
        details: dict[str, Any] = {}
        if paged:
            from rotalm.core.lab import enrich

            observed, details = enrich(engine, staged)
            for part in batched(observed, 128):
                check_cancel()
                artifacts.append(
                    db.publish(run, b"".join(canonical(r) + b"\n" for r in part))
                )
        report = {
            **details,
            "hardware": fingerprint(
                [
                    platform.system(),
                    platform.processor(),
                    os.cpu_count(),
                    getattr(
                        getattr(engine, "torch", None), "get_num_threads", lambda: None
                    )(),
                ]
            ),
            "peak_bytes": getattr(psutil.Process().memory_info(), "peak_wset", None),
            "capacity": args.capacity,
            "tau": args.tau,
            "execution": "mass" if args.tau < 1 else "full",
            "phase": "prefill+decode",
            "engine_ttft_ns": instants[0] - start if instants else None,
            "latency_ns": monotonic_ns() - start,
            "tpot_ns": (instants[-1] - instants[0]) / (len(instants) - 1)
            if len(instants) > 1
            else None,
            "schema_version": 1,
            "run_id": run,
            "profile": args.profile,
            "source": "synthetic" if synthetic else "live_model",
            "policy": args.policy,
            "mode": "instrumented",
            "revision": engine.spec.revision if engine.spec else None,
            "software": {
                name: software(name) for name in ("rotalm", "transformers", "torch")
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
        if managed:
            return report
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
        if managed:
            raise DomainError("CANCEL") from None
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
        if not managed:
            db.transition(run, "failed", "internal")
        raise error from None
    finally:
        engine.close()
        if temp:
            temp.cleanup()
