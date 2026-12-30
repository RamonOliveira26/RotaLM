from dataclasses import replace
from importlib.util import find_spec
import json
from pathlib import Path
import subprocess
import sys
import pytest
from rotalm.bench.ablation import DESIGN, Cell, contrasts
from rotalm.bench.divergence import difference
from rotalm.config.schema import Settings
from rotalm.model.backend import GenerationRequest
from rotalm.model.miniature import INPUT, tiny_granite
from rotalm.model.paged_granite import Paged
from rotalm.policy.context_gate import Gate
from rotalm.runtime.packing import pack, reopen
from rotalm.runtime.pool import Pool
from rotalm.runtime.sparse_execution import SparsePaged


def test_design():
    rows = []
    for execution, policy in DESIGN:
        elapsed = (
            100
            + int(policy != "lru") * 4
            - int(policy == "contextual") * 9
            - int(execution != "full") * 20
            + int(execution == "conditional") * 5
            + int(execution == "mass" and policy == "contextual") * 2
        )
        rows.append(Cell(execution, policy, "A", "v1", elapsed, 8, 4, 3, 1, 200))
    assert contrasts(rows)["effects"]["elapsed_ns"] == dict(
        search=4, traffic=-9, selection=-20, conditional=5, interaction=2
    )
    with pytest.raises(ValueError):
        contrasts(rows[:-1])
    with pytest.raises(ValueError):
        contrasts([replace(rows[0], protocol="B"), *rows[1:]])
    assert (
        contrasts([replace(rows[0], status="blocked_external"), *rows[1:]])["effects"]
        is None
    )


def worker(root, mode):
    import torch

    torch.set_num_threads(1)
    source = root / "tiny"
    if mode == "prepare":
        tiny_granite().save_pretrained(source)
        pack(source, root / "pack", "tiny")
        return
    args = source, reopen(root / "pack", source), Pool(9216, 2, layers=2)
    if mode == "full":
        engine = Paged(*args, miniature=True, eos=())
    else:
        cfg = Settings(
            mode="instrumented",
            execution="mass",
            experimental=True,
            tau=0.5 if mode == "mass" else 1.0,
            layers=2,
        )
        engine = SparsePaged(
            *args, miniature=True, eos=(), settings=cfg, gate=Gate("tiny")
        )
    try:
        engine.open()
        logits = []

        def save(module, args, out):
            logits.append(out.logits[0, -1].tolist())

        handle = engine.model.register_forward_hook(save)
        try:
            ids = [
                e.token
                for e in engine.stream(
                    GenerationRequest(INPUT, 3, dispatch=True, selection=mode != "full")
                )
            ]
        finally:
            handle.remove()
        data = dict(
            ids=ids,
            logits=logits,
            pairs=sum(w.pairs for w in engine.dispatch.work),
            reads=engine.store.stats.logical_bytes,
        )
        (root / (mode + ".json")).write_text(json.dumps(data))
    finally:
        engine.close()


@pytest.mark.slow
@pytest.mark.skipif(find_spec("torch") is None, reason="perfil CPU")
def test_mini(tmp_path):
    results = {}
    for mode in ("prepare", "full", "mass", "tau1"):
        subprocess.run(
            [sys.executable, __file__, str(tmp_path), mode], timeout=1500, check=True
        )
        if mode != "prepare":
            results[mode] = json.loads((tmp_path / (mode + ".json")).read_text())
    assert results["full"] == results["tau1"]
    a, b = results["full"], results["mass"]
    drift = difference(0, a["logits"][0], b["logits"][0], 0.0)
    print(
        a["pairs"],
        b["pairs"],
        a["reads"],
        b["reads"],
        drift.js,
        drift.max_error,
        a["ids"],
        b["ids"],
    )
    assert b["pairs"] < a["pairs"] and drift.js > 0 and drift.max_error > 0


if __name__ == "__main__":
    worker(Path(sys.argv[1]), sys.argv[2])
