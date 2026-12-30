"""Fila limitada de transferências por execução. Produtor cooperativo."""

from collections.abc import Callable
from dataclasses import dataclass, field
from threading import Condition, Event, Thread
from time import perf_counter_ns
from rotalm.core.errors import DomainError
from rotalm.core.identity import new_id
from rotalm.runtime.pool import Key


@dataclass
class Job:
    key: Key
    version: str
    mandatory: bool
    deadline: int | None
    reservation: str = field(default_factory=new_id)
    state: str = "queued"
    done: Event = field(default_factory=Event)
    cancelled: Event = field(default_factory=Event)
    issued: int = field(default_factory=perf_counter_ns)
    started: int | None = None
    completed: int | None = None
    error: Exception | None = None
    late: bool = False
    promoted: bool = False

    def wait(self, timeout: float = 30) -> None:
        if not self.done.wait(timeout):
            raise TimeoutError("Tempo de espera excedido")
        if self.error:
            raise self.error
        if self.state != "ready":
            raise DomainError("CANCEL")


class Scheduler:
    def __init__(
        self,
        produce: Callable[[Job], None],
        capacity: int,
        workers: int = 1,
        *,
        clock: Callable[[], int] = perf_counter_ns,
    ):
        if min(capacity, workers) < 1:
            raise ValueError("Fila inválida")
        self.version = new_id()
        self.capacity = capacity
        self.produce = produce
        self.clock = clock
        self.active: dict[Key, Job] = {}
        self.queue: list[Job] = []
        self.lock = Condition()
        self.closed = False
        self.threads = [
            Thread(target=self._worker, daemon=True) for _ in range(workers)
        ]
        for thread in self.threads:
            thread.start()

    def _finish(self, job: Job, state: str) -> None:
        job.state = state
        job.completed = self.clock()
        job.late = job.deadline is not None and job.completed > job.deadline
        del self.active[job.key]
        job.done.set()
        self.lock.notify_all()

    def submit(
        self, key: Key, *, mandatory: bool = False, deadline: int | None = None
    ) -> Job:
        with self.lock:
            if self.closed:
                raise DomainError("CANCEL")
            if key in self.active:
                current = self.active[key]
                if current.cancelled.is_set():
                    raise DomainError("CANCEL")
                if mandatory and not current.mandatory:
                    current.mandatory = current.promoted = True
                return current
            job = Job(key, self.version, mandatory, deadline, issued=self.clock())
            if not mandatory and deadline is not None and deadline <= job.issued:
                self.active[key] = job
                self._finish(job, "expired")
                return job
            if len(self.queue) >= self.capacity:
                victim = next(
                    (j for j in reversed(self.queue) if not j.mandatory), None
                )
                if not mandatory or victim is None:
                    raise DomainError("RESOURCE")
                self.cancel(victim)
            self.active[key] = job
            self.queue.append(job)
            self.lock.notify()
            return job

    def cancel(self, job: Job) -> bool:
        with self.lock:
            if self.active.get(job.key) is not job or job.mandatory:
                return False
            job.cancelled.set()
            if job.state == "queued":
                self.queue.remove(job)
                self._finish(job, "cancelled")
            return True

    def _worker(self) -> None:
        while True:
            with self.lock:
                self.lock.wait_for(lambda: self.closed or bool(self.queue))
                if self.closed:
                    return
                job = min(self.queue, key=lambda j: not j.mandatory)
                self.queue.remove(job)
                job.started = self.clock()
                if (
                    not job.mandatory
                    and job.deadline is not None
                    and job.started >= job.deadline
                ):
                    self._finish(job, "expired")
                    continue
                job.state = "copying"
            try:
                self.produce(job)
            except Exception as exc:
                job.error = exc.with_traceback(None)
            with self.lock:
                state = "failed" if job.error else "ready"
                if self.closed or job.cancelled.is_set() or self.version != job.version:
                    state = "cancelled"
                    job.error = None
                self._finish(job, state)

    def shutdown(self, timeout: float = 30) -> None:
        with self.lock:
            self.closed = True
            for job in list(self.active.values()):
                job.cancelled.set()
                if job.state == "queued":
                    self.queue.remove(job)
                    self._finish(job, "cancelled")
            self.lock.notify_all()
        for thread in self.threads:
            thread.join(timeout)
            if thread.is_alive():
                raise TimeoutError("Produtor ainda em execução")

    def audit(self) -> tuple[int, int, int]:
        with self.lock:
            return (
                len(self.queue),
                len(self.active),
                sum(t.is_alive() for t in self.threads),
            )
