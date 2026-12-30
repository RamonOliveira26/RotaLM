from importlib.util import find_spec
from threading import Event
from time import perf_counter_ns
import pytest
from rotalm.model.miniature import tiny_granite
from rotalm.runtime.prefetch_cpu import Prefetch
from rotalm.runtime.dispatch_cpu import Dispatcher
from rotalm.runtime.pool import Pool
from rotalm.runtime.weight_store import WeightStore
from rotalm.runtime.packing import pack


@pytest.mark.skipif(find_spec("torch") is None, reason="perfil CPU")
def test_prefetch(tmp_path):
    import torch

    torch.set_num_threads(1)
    tiny_granite().save_pretrained(tmp_path)
    blocks = pack(tmp_path, tmp_path / "blocks", "tiny")
    with WeightStore(blocks) as store:

        def execute(d, i, layer=0):
            return d.execute(
                layer, torch.ones(1, 1, 16), torch.tensor([[i]]), torch.ones(1, 1)
            )

        baseline = Dispatcher(store, Pool(4608, 1, layers=2))
        answers = [execute(baseline, i) for i in range(4)]
        for sync in (True, False):
            p = Prefetch(sync=sync)
            d = Dispatcher(store, Pool(4608, 1, layers=2), p)
            p.prepare(d)
            start = perf_counter_ns()
            try:
                p.plan(0, [0])
                if not sync:
                    next(iter(p.jobs.values())).wait()
                assert (
                    torch.equal(execute(d, 0), answers[0])
                    and p.log[0].first
                    and p.events[-1].hits == (0,)
                )
                p.plan(0, [1])
                if not sync:
                    next(iter(p.jobs.values())).wait()
                assert (
                    torch.equal(execute(d, 2), answers[2])
                    and p.log[1].discard
                    and not p.log[1].first
                )
                p.plan(1, [2])
                assert torch.equal(execute(d, 3), answers[3])
                assert torch.equal(execute(d, 2, 1), execute(baseline, 2, 1))
                assert d.pool.peak <= 4608
                print(sync, perf_counter_ns() - start, p.wait_ns, p.overlap_ns())
            finally:
                p.close()
        p = Prefetch()
        d = Dispatcher(store, Pool(4608, 1, layers=2), p)
        p.prepare(d)
        original = d.loader
        started, release = Event(), Event()

        def blocked(*args):
            started.set()
            assert release.wait(15)
            original(*args)

        d.loader = blocked
        try:
            p.plan(0, [1])
            assert started.wait(15)
            pending = next(iter(p.jobs.values()))
            p.plan(1, [1])
            assert p.scheduler.cancel(list(p.jobs.values())[1])
            with p.scheduler.lock:
                p.scheduler.submit(pending.key, mandatory=True)
                release.set()
            assert torch.equal(execute(d, 1), answers[1]) and pending.promoted
            assert d.transfers[0] == 1

            def broken(*args):
                d.loader = original
                raise OSError()

            p.plan(1, [])
            d.loader = broken
            p.plan(0, [2])
            assert torch.equal(execute(d, 2), answers[2]) and p.failed == 1
        finally:
            release.set()
            p.close()
        assert p.scheduler.audit() == (0, 0, 0)
