import pytest
from math import log
from rotalm.bench.divergence import fixed, free, restart_exact
from rotalm.core.errors import DomainError
from rotalm.runtime.native import Native
from rotalm.model.backend import GenerationRequest, OutputEvent


def test_fixed():
    a = {f"{i}.logits": [1.0e20, -1.0e20] for i in range(3)}
    b = {**a, "1.logits": [-1.0e20, 1.0e20]}
    assert fixed(a, a, [0.0] * 3, 0.0)["first"] is None
    result = fixed(a, b, [0.0, 0.25, 0.4], 0.01)
    assert (
        result["first"] == result["stop_step"] == 1 and result["failure"] == "js_limit"
    )
    assert (
        result["steps"][-1].js == pytest.approx(log(2)) and result["agreement"] == 0.5
    )
    with pytest.raises(DomainError):
        fixed(a, b, [], 1.0)
    with pytest.raises(DomainError):
        fixed(a, b, [0.0] * 3, 1.0, timed=True)
    assert free((1,), (1, 2), "eos", "length")["first"] == 1
    assert not free((1, 2), (1, 2), "length", "eos")["same_end"]
    assert free((1,), (2,), "eos", "eos")["first"] == 0


def test_fresh():
    class Demo(Native):
        def open(self):
            self.model = object()

        def stream(self, req):
            assert not req.selection and self.past is None and req.tokens == (1, 3)
            yield OutputEvent(0, 4, "eos")

    dirty = Demo()
    dirty.past = object()
    request = GenerationRequest((1, 3), 4, selection=True)
    with pytest.raises(DomainError):
        restart_exact(lambda: dirty, request)
    assert restart_exact(Demo, request) == (4,)
