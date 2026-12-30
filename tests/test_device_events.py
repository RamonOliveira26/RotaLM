from types import SimpleNamespace
import pytest
from rotalm.runtime.device_events import coverage, summarize
from rotalm.runtime.dispatch_cuda import Accelerator, Slot
from rotalm.runtime.pool import Key


def test_coverage():
    assert coverage([(0, 10), (4, 12)]) == (12, 6)
    assert coverage([(4, 12), (3, 6), (1, 5), (12, 13)]) == (12, 3)
    assert coverage([]) == (0, 0)
    with pytest.raises(ValueError):
        coverage([(2, 1)])
    report = summarize(
        [
            ("a", "copy", 0, 10),
            ("a", "kernel", 4, 12),
            ("b", "kernel", 0, 12),
            ("a", "wait", 0, 20),
        ]
    )
    assert report["a"] == dict(
        copy_ns=10, kernel_ns=8, wait_ns=20, union_ns=12, overlap_ns=6
    )
    assert report["b"]["overlap_ns"] == 0


def test_in_flight():
    key = Key("r", 0, 0)
    accel = object.__new__(Accelerator)
    accel.hits = accel.decision_ns = 0
    accel.d = SimpleNamespace(spec=lambda *args: (key, 1, 0))
    ready = False
    accel.slots = [Slot(None, None, key, SimpleNamespace(query=lambda: ready))]
    accel.fetch(0, 0)
    assert accel.hits == 0
    ready = True
    accel.fetch(0, 0)
    assert accel.hits == 1
