"""Paridade numérica CPU com trabalhadores sequenciais e dados públicos."""

import json
from importlib import import_module
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from typing import Any
import numpy as np
import psutil
from rotalm.core.hardware import granite
from rotalm.core.errors import DomainError
from rotalm.model.miniature import INPUT
from rotalm.model.backend import GenerationRequest
from rotalm.model.paged_granite import Paged
from rotalm.model.registry import REVISION, state_root
from rotalm.model.tokenize import EXAMPLES, local_tokenizer, encode
from rotalm.runtime.native import Native
from rotalm.runtime.packing import pack, reopen
from rotalm.runtime.pool import Pool
from rotalm.runtime.residency import Residency
from rotalm.runtime.trace import observe, Route

TOLERANCE = {("cpu", "fp32"): (1e-6, 1e-5)}
Snapshot = dict[str, Any]


def compare(
    ref: Snapshot, trial: Snapshot, device: str = "cpu", dtype: str = "fp32"
) -> dict[str, Any]:
    atol, rtol = TOLERANCE[device, dtype]
    first = None
    peak = relative = 0.0
    margins = []
    if not ref or not any(k.endswith(".token") for k in ref):
        raise DomainError("INTEGRITY")
    for name in dict.fromkeys([*ref, *trial]):
        if name not in ref or name not in trial or ref[name].shape != trial[name].shape:
            first = first or name
            continue
        a, b = ref[name], trial[name]
        if a.dtype != b.dtype or not np.isfinite(a).all() or not np.isfinite(b).all():
            first = first or name
            continue
        if name.endswith((".token", ".ids")):
            if not np.array_equal(a, b):
                first = first or name
            continue
        if name.endswith(".logits"):
            for x in (a, b):
                best = np.partition(x.flatten(), -2)[-2:]
                margins.append(float(best[1] - best[0]))
        delta = np.abs(a.astype(float) - b)
        peak = max(peak, float(delta.max()))
        relative = max(relative, float((delta / np.maximum(np.abs(a), atol)).max()))
        if not np.allclose(b, a, atol=atol, rtol=rtol):
            first = first or name
    return dict(
        exact=first is None,
        first=first,
        max_abs=peak,
        max_relative=relative,
        min_margin=min(margins, default=None),
        near_tie=any(m <= 2 * atol for m in margins),
        arrays=len(ref),
        atol=atol,
        rtol=rtol,
    )


def capture(engine: Native, tokens: tuple[int, ...], forced: bool) -> Snapshot:
    result: Snapshot = {}
    model = engine.model
    handles = []
    step = 0

    def routes(items: tuple[Route, ...]) -> None:
        for r in items:
            key = f"{r.step}.{r.layer}.{r.token_pos}"
            result[key + ".ids"] = np.asarray(r.experts)
            result[key + ".weights"] = np.asarray(r.weights, dtype=np.float32)

    def layer_hook(i: int) -> Any:
        def save(module: Any, args: Any, out: Any) -> None:
            hidden = out[0] if isinstance(out, tuple) else out
            result[f"{step}.{i}.state"] = hidden[0, -1].detach().cpu().numpy().copy()

        return save

    def head(module: Any, args: Any, out: Any) -> None:
        result[f"{step}.logits"] = out.logits[0, -1].detach().cpu().numpy().copy()

    try:
        for i, layer in enumerate(model.model.layers):
            handles.append(layer.register_forward_hook(layer_hook(i)))
        handles.append(model.register_forward_hook(head))
        with observe(model, routes, limit=1):
            for event in engine.stream(GenerationRequest(tokens, 3)):
                result[f"{step}.token"] = np.asarray(event.token)
                if forced and not event.reason:
                    engine.generated[-1] = tokens[step % len(tokens)]
                step += 1
    finally:
        for handle in handles:
            handle.remove()
    return result


def paged(folder: Path, mini: bool, slots: int, full: bool = False) -> Paged:
    source = folder / "tiny" if mini else state_root() / REVISION
    blocks = reopen(folder / "pack", source)
    layers = 1 + max(b.key.layer for b in blocks.blocks)
    gate = next(b for b in blocks.blocks if b.key.projection == "gate")
    unit = 3 * gate.shape[0] * gate.shape[1] * 4
    stage = gate.size if gate.key.dtype == "BF16" else 0
    pool = Pool((unit * slots + stage) * layers, slots, layers=layers)
    return Paged(
        source,
        blocks,
        pool,
        miniature=mini,
        control=Residency("full" if full else "lru"),
        eos=(),
    )


def worker(folder: Path, variant: str, case: str) -> None:
    torch = import_module("torch")
    torch.set_num_threads(1)
    torch.use_deterministic_algorithms(True)
    mini = case == "mini"
    tokens = INPUT if mini else encode(local_tokenizer(), EXAMPLES[case]).tokens
    engine: Native
    if variant == "native":
        engine = Native(miniature=mini, eos=())
    else:
        engine = paged(
            folder,
            mini,
            (4 if mini else 32) if variant == "full" else 1,
            variant == "full",
        )
    try:
        engine.open()
        if variant == "native":
            source = folder / "tiny" if mini else state_root() / REVISION
            if mini:
                engine.model.save_pretrained(source, safe_serialization=True)
            pack(source, folder / "pack", "tiny" if mini else REVISION, copy=mini)
        for mode in ("forced", "free"):
            np.savez(
                folder / f"{variant}-{mode}.npz",
                **capture(engine, tokens, mode == "forced"),
            )
    finally:
        engine.close()


def run(case: str = "mini") -> dict[str, Any]:
    if case != "mini":
        if case not in EXAMPLES:
            raise DomainError("CONFIG")
        if psutil.virtual_memory().available < granite()["total"]:
            raise DomainError("RESOURCE")
    reports = {}
    with TemporaryDirectory() as tmp:
        folder = Path(tmp)
        for variant in ("native", "full", "paged"):
            subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "rotalm.bench.parity",
                    "--worker",
                    tmp,
                    variant,
                    case,
                ],
                check=True,
                timeout=1800,
            )
            if variant == "native":
                continue
            for mode in ("forced", "free"):
                with (
                    np.load(folder / f"native-{mode}.npz", allow_pickle=False) as a,
                    np.load(folder / f"{variant}-{mode}.npz", allow_pickle=False) as b,
                ):
                    reports[f"{variant}-{mode}"] = compare(dict(a), dict(b))
    return reports


if __name__ == "__main__":
    if sys.argv[1:2] == ["--worker"]:
        worker(Path(sys.argv[2]), sys.argv[3], sys.argv[4])
    else:
        report = run(sys.argv[1] if len(sys.argv) > 1 else "mini")
        print(json.dumps(report))
        sys.exit(int(any(not entry["exact"] for entry in report.values())))
