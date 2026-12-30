from types import SimpleNamespace as NS
import pytest
from rotalm.runtime.native import Native
from rotalm.model.backend import GenerationRequest, OutputEvent
from rotalm.runtime.recovery import attempt, totals
from rotalm.runtime.pool import Pool, Key
from rotalm.runtime.contextual import Contextual
from rotalm.policy.history import History
from rotalm.policy.planner import Planner
from rotalm.policy.search_exact import Corpus
from rotalm.policy.search_index import Indexed
from rotalm.core.errors import DomainError

req = GenerationRequest((1,), 2)


class Control(Native):
    def __init__(self, error=None):
        super().__init__(miniature=True)
        self.error = error
        self.pool = Pool(64, 1)
        self.store = NS(stats=NS(logical_bytes=0))

    def open(self):
        self.model = object()

    def stream(self, request):
        self.past = object()
        yield OutputEvent(0, 2)

        def load(dst, tmp):
            dst[0] = 9
            self.store.stats.logical_bytes += 1
            if self.error:
                raise self.error

        with self.pool.acquire(Key("tiny", 0, 0), 1, load) as view:
            yield OutputEvent(1, view[0], "length")

    def close(self):
        super().close()
        for k in list(self.pool.entries):
            self.pool.discard(k)


@pytest.mark.parametrize(
    "failure,cause",
    [
        (MemoryError(), "budget"),
        (InterruptedError(), "source"),
        (FileNotFoundError(), "missing"),
        (RuntimeError(), "device"),
        (DomainError("CANCEL"), "cancel"),
    ],
)
def test_restart(failure, cause):
    engine = Control(failure)
    row = attempt(lambda: engine, req)
    assert (
        row.cause == cause
        and row.message.endswith(".")
        and row.tokens == ()
        and row.read_bytes == 1
    )
    assert engine.past is engine.model is None and engine.pool.usage() == 0
    other = attempt(Control, req, row)
    assert (
        other.id == row.restart_id
        and other.previous == row.id
        and other.tokens == (2, 9)
    )
    stats = totals([row, other])
    assert (
        stats["mean_ns"] is None
        and stats["total_ns"] == row.duration_ns + other.duration_ns
    )
    with pytest.raises(ValueError):
        totals([other, other])


def test_bad_index():
    meta = Corpus("a", "bad", 17, 4, 0, "prefill", 1, "split", 0)
    policy = Contextual(
        "contextual",
        History(1, 4),
        1,
        {("prefill", 0): Indexed(meta, ())},
        {},
        Planner(1, 100, 1),
        1,
        sync=True,
    )

    def bind(engine):
        engine.dispatch = NS(
            pool=Pool(64, 1, layers=1), revision="tiny", control=policy
        )
        policy.prepare(engine.dispatch)
        policy.step = 0
        policy.decide(0, "input", "email")

    row = attempt(Control, req, prepare=bind)
    assert (
        row.status == "degraded" and row.tokens == (2, 9) and policy.strategy == "lru"
    )
    assert totals([row])["mean_ns"] is None and "sob demanda" in row.message
