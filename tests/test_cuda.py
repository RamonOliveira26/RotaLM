from importlib.util import find_spec
import json
from pathlib import Path
import subprocess
import sys
import pytest
from rotalm.core.errors import DomainError
from rotalm.runtime.dispatch_cuda import Slot, CudaPaged
from rotalm.runtime.pool import Pool, Key
from rotalm.runtime.packing import pack
from rotalm.model.miniature import INPUT


def test_dependencies():
    sequence = []

    class Event:
        def query(self):
            return False

        def synchronize(self):
            sequence.append("host")

    class Stream:
        def wait_event(self, event):
            sequence.append("copy" if event is used else "compute")

    used = Event()
    slot = Slot(None, None, Key("a", 0, 1), Event(), used)
    slot.consume(Stream())
    slot.overwrite(Stream())
    assert sequence == ["compute", "host", "copy"]
    with pytest.raises(DomainError):
        slot.consume(Stream())


def reference(source):
    import torch
    from rotalm.model.miniature import tiny_granite

    model = tiny_granite()
    model.save_pretrained(source)
    with torch.inference_mode():
        out = model.cuda()(torch.tensor([INPUT], device="cuda"), use_cache=False)
    (source / "ref.json").write_text(json.dumps(out.logits.tolist()))


@pytest.mark.cuda
def test_cuda(tmp_path):
    if find_spec("torch") is None:
        pytest.skip("perfil sem torch")
    import torch

    if not torch.cuda.is_available():
        pytest.skip("CUDA indisponível")
    source = tmp_path / "tiny"
    subprocess.run([sys.executable, __file__, str(source)], check=True, timeout=900)
    blocks = pack(source, tmp_path / "pack", "tiny")
    expected = torch.tensor(json.loads((source / "ref.json").read_text()))
    for slots in (1, 3):
        backend = CudaPaged(
            source,
            blocks,
            Pool(slots * 2304, slots),
            device_limit=1048576,
            miniature=True,
        )
        try:
            backend.open()
            backend.accel.measure()
            with torch.inference_mode():
                for _ in range(64):
                    actual = backend.model(
                        torch.tensor([INPUT], device="cuda"), use_cache=False
                    )
                    torch.testing.assert_close(
                        actual.logits.cpu(), expected, rtol=1e-5, atol=1e-6
                    )
            a = backend.accel
            report = a.report()
            assert report["host"]["wall_ns"] > 0 and report["cuda:0"]["kernel_ns"] > 0
            assert report["cuda:0"]["copy_ns"] > 0 and report["cuda:0"]["wait_ns"] >= 0
            assert a.h2d >= 2304 and a.count_bytes == 64 * 2 * 4 * 8
            assert a.host_bytes == a.device_bytes == slots * 2304
            assert all(s.host.is_pinned() for s in a.slots)
        finally:
            backend.close()
        assert not a.slots


if __name__ == "__main__":
    reference(Path(sys.argv[1]))
