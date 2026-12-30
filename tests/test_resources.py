from time import perf_counter_ns
import pytest
from rotalm.bench.resources import Monitor, Sensor, energy, interference
from rotalm.runtime.pool import Pool


def test_sensor():
    s = Sensor(lambda: 20, "máquina", "W", 0.1, None)
    assert energy(s, [(0, 20), (2 * 10**9, 20)], 3 * 10**9)["joules"] == 40
    assert energy(s, [(0, 0), (10**9, 10), (3 * 10**9, 20)], 3 * 10**9)["joules"] == 35
    assert energy(s, [(0, 0), (100, 10)], 99)["joules"] is None
    assert (
        energy(Sensor(lambda: 0, "placa", "J", 0.1, 0.1), [(1, 9), (2, 1)], 4)["resets"]
        == 1
    )
    with pytest.raises(ValueError):
        Monitor(hz=0)


def test_cancel():
    def bad():
        raise OSError

    with (
        pytest.raises(InterruptedError),
        Monitor(sensor=Sensor(bad, "host", "W", 1, None)) as m,
    ):
        raise InterruptedError
    assert (
        not m.thread.is_alive()
        and m.report()["energy"]["joules"] is None
        and "energy" in m.errors
    )


def test_interference():
    def work():
        return sum(i * i for i in range(50000))

    start = perf_counter_ns()
    a = work()
    base = perf_counter_ns() - start
    start = perf_counter_ns()
    with Monitor(pool=Pool(128, 2)) as m:
        b = work()
    elapsed = perf_counter_ns() - start
    print(base, elapsed, interference(base, elapsed))
    assert (
        a == b
        and m.report()["peaks"]["rss_bytes"] > 0
        and m.report()["energy"]["joules"] is None
    )
    assert (
        interference(100, 120)["excessive"] and not interference(200, 199)["excessive"]
    )


@pytest.mark.cuda
def test_gpu_monitor():
    torch = pytest.importorskip("torch")
    if not torch.cuda.is_available():
        pytest.skip("CUDA indisponível")
    with Monitor(cuda="cuda:0") as m:
        x = torch.ones(1000, device="cuda:0")
        m.sample()
    assert m.peaks["reserved_bytes"] >= m.peaks["allocated_bytes"] >= x.numel() * 4
    assert m.peaks["global_used_bytes"] > 0
