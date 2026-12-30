from importlib.util import find_spec
from pathlib import Path
import pytest
from rotalm.data.traces import raw
from rotalm.replay.engine import Replay, Budget
from rotalm.runtime.residency import Residency
from rotalm.runtime.pool import Pool
from rotalm.runtime.dispatch_cpu import Dispatcher
from rotalm.runtime.weight_store import WeightStore
from rotalm.runtime.packing import pack
from rotalm.model.miniature import tiny_granite
from rotalm.core.errors import DomainError


def test_config():
    with pytest.raises(DomainError):
        Residency("lru", ((0, 1),))


@pytest.mark.skipif(find_spec("torch") is None, reason="perfil CPU")
def test_controls(tmp_path):
    import torch

    tiny_granite().save_pretrained(tmp_path)
    rows = list(raw(Path("examples/public/manual.jsonl")))
    u = 2304
    x = torch.ones(1, 1, 16)
    with WeightStore(pack(tmp_path, tmp_path / "blocks", "tiny")) as store:
        for slots in (1, 2, 4):
            for mode in ("none", "lru", "full", "fixed"):
                control = Residency(mode, ((0, 1),) if mode == "fixed" else ())
                pool = Pool(2 * slots * u, slots, layers=2)
                d = Dispatcher(store, pool, control)
                if (mode == "full" and slots < 4) or (mode == "fixed" and slots == 1):
                    with pytest.raises(DomainError):
                        control.prepare(d)
                    assert not pool.entries
                    continue
                results = [
                    d.execute(
                        0, x, torch.tensor([r["experts"]]), torch.tensor([r["weights"]])
                    )
                    for r in rows
                ]
                if slots == 1 and mode == "none":
                    expected = results
                for a, b in zip(expected, results, strict=True):
                    torch.testing.assert_close(a, b)
                events = control.events
                assert pool.peak <= pool.limit and all(
                    e.read_bytes == e.loads * u for e in events
                )
                if mode == "lru" and slots >= 2:
                    for a, b in zip(
                        events, Replay(Budget(slots)).run(rows), strict=True
                    ):
                        assert (a.hits, a.misses, a.after, a.loads) == (
                            b.hits,
                            b.misses,
                            b.after,
                            len(b.loads),
                        )
                if mode == "none":
                    assert all(e.after == () and e.loads == 2 for e in events)
                if mode == "full":
                    assert pool.usage() == control.initial_bytes == 8 * u and all(
                        not e.loads for e in events
                    )
                if mode == "fixed":
                    assert all(e.after == (1,) for e in events)
        d = Dispatcher(store, Pool(u, 1))
        d.execute(
            0, x.expand(1, 3, 16), torch.tensor([[0, 1]] * 3), torch.ones(3, 2) / 2
        )
        event = d.control.events[-1]
        assert len(event.misses) == 6 and event.loads == 2 and d.pool.peak == u
