from importlib.util import find_spec
from pathlib import Path
import subprocess
import sys
import pytest
import json

from rotalm.model.paged_granite import Paged, inventory
from rotalm.core.errors import DomainError
from rotalm.runtime.packing import pack
from rotalm.runtime.pool import Pool


def reference(path):
    import torch
    from rotalm.model.miniature import tiny_granite, INPUT

    model = tiny_granite()
    model.save_pretrained(path, safe_serialization=True)
    with torch.inference_mode():
        out = model(torch.tensor([INPUT]), output_hidden_states=True, use_cache=False)
    (path / "control.json").write_text(
        json.dumps([x.tolist() for x in (*out.hidden_states, out.logits)])
    )


@pytest.mark.skipif(find_spec("torch") is None, reason="perfil CPU")
def test_paged(tmp_path):
    source = tmp_path / "source"
    subprocess.run([sys.executable, __file__, str(source)], check=True, timeout=900)
    import torch
    from rotalm.model.miniature import INPUT

    expected = json.loads((source / "control.json").read_text())
    blocks = pack(source, tmp_path / "pack", "tiny")
    unit = 3 * 12 * 16 * 4
    for slots in (1, 8):
        pool = Pool(slots * unit, slots)
        backend = Paged(source, blocks, pool, miniature=True)
        backend.open()
        try:
            with torch.inference_mode():
                result = backend.model(
                    torch.tensor([INPUT]), output_hidden_states=True, use_cache=False
                )
            for value, control in zip(
                (*result.hidden_states, result.logits), expected, strict=True
            ):
                torch.testing.assert_close(
                    value, torch.tensor(control), rtol=1e-5, atol=1e-6
                )
            assert (
                pool.usage()
                == min(
                    slots,
                    len(
                        {(w.layer, j) for w in backend.dispatch.work for j in w.groups}
                    ),
                )
                * unit
            )
            assert any(row["tied"] for row in inventory(backend.model))
            backend.model.register_buffer("bad_view", torch.ones(10)[1:])
            with pytest.raises(DomainError):
                inventory(backend.model)
            del backend.model.bad_view
            backend.model.model.layers[
                0
            ].block_sparse_moe.input_linear = torch.nn.Linear(16, 24)
            with pytest.raises(DomainError):
                inventory(backend.model)
        finally:
            backend.close()
        assert pool.usage() == 0


if __name__ == "__main__":
    reference(Path(sys.argv[1]))
