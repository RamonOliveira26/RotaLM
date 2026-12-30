from importlib.util import find_spec
import pytest
from rotalm.bench.calibration import sample, calibrate, estimate, environment
from rotalm.model.registry import REVISION, state_root
from rotalm.runtime.packing import pack
from rotalm.model.miniature import tiny_granite


def test_control():
    for step in (1, 10):
        ticks = iter(range(0, 1000, step))
        result = sample(
            lambda: 5, lambda v: v == 5, clock=lambda: next(ticks), resolution=1
        )
        assert result["median_ns"] == step and result["mad_ns"] == 0
        assert result["valid"] == (step == 10)
    with pytest.raises(ValueError):
        sample(lambda: 0, bool)
    assert estimate(None, {}, 1, 1) == (None, "ausente")
    assert estimate({"environment": {}}, {}, 1, 1)[0] is None


def check(p, device):
    table = calibrate(p, device)
    print(table["classes"])
    env = environment(p, device)
    size = int(next(iter(table["classes"])))
    assert estimate(table, env, size, 1)[0]
    for field in env:
        assert estimate(table, {**env, field: "changed"}, size, 1)[0] is None


@pytest.mark.skipif(find_spec("torch") is None, reason="perfil CPU")
def test_small(tmp_path):
    tiny_granite().save_pretrained(tmp_path)
    p = pack(tmp_path, tmp_path / "pack", "tiny")
    check(p, "cpu")
    check(p, "cpu")


@pytest.mark.model
def test_real(tmp_path):
    p = pack(state_root() / REVISION, tmp_path / "pack", REVISION, copy=False)
    check(p, "cpu")
    check(p, "cpu")


@pytest.mark.cuda
def test_device(tmp_path):
    torch = pytest.importorskip("torch")
    if not torch.cuda.is_available():
        pytest.skip("sem CUDA")
    tiny_granite().save_pretrained(tmp_path)
    check(pack(tmp_path, tmp_path / "pack", "tiny"), "cuda:0")
