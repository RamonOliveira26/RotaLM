"""Uma tentativa tem recursos próprios. Reinício sempre explícito."""

from collections.abc import Callable
from dataclasses import dataclass
from time import perf_counter_ns
from rotalm.core.errors import DomainError
from rotalm.core.identity import new_id
from rotalm.model.backend import GenerationRequest
from rotalm.runtime.native import Native
from rotalm.runtime.prefetch_cpu import Prefetch

MESSAGES = {
    "prediction": "Previsão indisponível. Geração mantida sob demanda.",
    "missing": "Arquivo indisponível. Confira o caminho e as permissões.",
    "source": "Origem interrompida ou inválida. Verifique os pesos.",
    "budget": "Memória ou orçamento insuficiente.",
    "device": "Falha no dispositivo de inferência.",
    "cancel": "Geração cancelada.",
    "internal": "Não foi possível concluir a execução.",
    "ok": "Geração concluída.",
}


def classify(error: Exception) -> str:
    if isinstance(error, DomainError):
        return {
            "INTEGRITY": "source",
            "MODEL": "missing",
            "RESOURCE": "budget",
            "CANCEL": "cancel",
        }.get(error.code, "internal")
    if isinstance(error, (MemoryError,)) or type(error).__name__ == "OutOfMemoryError":
        return "budget"
    if isinstance(error, (FileNotFoundError, PermissionError)):
        return "missing"
    if isinstance(error, (EOFError, OSError)):
        return "source"
    if isinstance(error, RuntimeError):
        return "device"
    return "internal"


@dataclass(frozen=True)
class Attempt:
    id: str
    previous: str | None
    status: str
    cause: str
    message: str
    duration_ns: int
    read_bytes: int | None
    tokens: tuple[int, ...]
    restart_id: str | None


def attempt(
    factory: Callable[[], Native],
    request: GenerationRequest,
    previous: Attempt | None = None,
    prepare: Callable[[Native], None] | None = None,
) -> Attempt:
    identifier = previous.restart_id if previous else new_id()
    if not identifier:
        raise ValueError("Tentativa concluída")
    start = perf_counter_ns()
    engine = None
    ids = []
    reason = "ok"
    read = None
    try:
        engine = factory()
        engine.open()
        if prepare:
            prepare(engine)
        for event in engine.stream(request):
            if event.reason == "cancelled":
                raise DomainError("CANCEL")
            if event.token is not None:
                ids.append(event.token)
        ctrl = getattr(getattr(engine, "dispatch", None), "control", None)
        if isinstance(ctrl, Prefetch) and ctrl.failed:
            reason = "prediction"
    except Exception as error:
        reason = classify(error)
    finally:
        if engine:
            try:
                engine.close()
            except Exception as error:
                reason = classify(error)
            if hasattr(engine, "store"):
                read = engine.store.stats.logical_bytes
    status = {"ok": "succeeded", "prediction": "degraded", "cancel": "cancelled"}.get(
        reason, "failed"
    )
    complete = status in ("succeeded", "degraded")
    return Attempt(
        identifier,
        previous.id if previous else None,
        status,
        reason,
        MESSAGES[reason],
        perf_counter_ns() - start,
        read,
        tuple(ids) if complete else (),
        None if status == "succeeded" else new_id(),
    )


def totals(rows: list[Attempt]) -> dict[str, int | None]:
    if len({r.id for r in rows}) != len(rows):
        raise ValueError("Tentativa duplicada")
    elapsed = sum(r.duration_ns for r in rows)
    invalid = sum(r.status != "succeeded" for r in rows)
    return dict(
        attempts=len(rows),
        invalid=invalid,
        total_ns=elapsed,
        mean_ns=elapsed // len(rows) if rows and not invalid else None,
    )
