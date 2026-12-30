"""Comparação diagnóstica em processos dedicados por variante."""

from importlib import import_module
import argparse
import json
from pathlib import Path
import sys
import subprocess
from tempfile import TemporaryDirectory
from time import perf_counter_ns
from typing import Any
import psutil
from rotalm.bench.calibration import calibrate, environment, estimate
from rotalm.bench.memory import Sampler
from rotalm.bench.parity import capture, compare, paged
from rotalm.cli.doctor import granite
from rotalm.core.identity import fingerprint
from rotalm.model.backend import GenerationRequest
from rotalm.model.paged_granite import Paged
from rotalm.model.registry import state_root, REVISION
from rotalm.model.tokenize import EXAMPLES, encode, local_tokenizer
from rotalm.policy.context import RULES
from rotalm.policy.history import History
from rotalm.policy.planner import Planner
from rotalm.policy.search_exact import Corpus, Profile
from rotalm.policy.search_index import Indexed
from rotalm.runtime.contextual import Contextual
from rotalm.runtime.native import Native
from rotalm.runtime.packing import pack
from rotalm.runtime.trace import observe, Route
import numpy as np

CASES = ("email-pt", "python-pt")
CAL = (
    "Redija uma carta agradecendo a visita.",
    "Implemente uma função que dobre um número.",
)
MODES = ("native", "full", "lru", "observe", "contextual")


def tokens(text: str, mini: bool) -> tuple[int, ...]:
    if mini:
        return (1, *(3 + b % 29 for b in text.encode()[:24]))
    return encode(local_tokenizer(), text).tokens


def fit(engine: Native) -> list[dict[str, Any]]:
    result = []
    for category, text in enumerate(CAL):
        routes: list[Route] = []
        with observe(engine.model, routes.extend):
            list(engine.stream(GenerationRequest(tokens(text, engine.miniature), 3)))
        for route in routes:
            if route.output_index is not None and route.step < 2:
                result.append(
                    dict(
                        category=category,
                        layer=route.layer,
                        phase=route.phase,
                        experts=route.experts,
                    )
                )
    return result


def policy(root: Path, engine: Paged, mode: str) -> Contextual:
    spec = engine.inspect()
    d = engine.dispatch
    layers = len(spec.layers)
    e, k = spec.layers[0].experts, spec.layers[0].top_k
    rows = json.loads((root / "profiles.json").read_text())
    indexes = {}
    dim = layers * e * 3
    for phase in ("prefill", "decode"):
        for layer in range(layers):
            meta = Corpus(
                "granite",
                d.revision,
                dim + len(RULES),
                e,
                layer,
                phase,
                1,
                fingerprint(CAL),
                17,
            )
            profiles = tuple(
                Profile(
                    str(r["category"]),
                    ((dim + r["category"], 1.0),),
                    tuple(float(i in r["experts"]) for i in range(e)),
                    1,
                )
                for r in rows
                if (r["phase"], r["layer"]) == (phase, layer)
            )
            indexes[phase, layer] = Indexed(meta, profiles)
    table = json.loads((root / "costs.json").read_text())
    size = d.spec(0, 0)[1]
    cost, _ = estimate(table, environment(engine.store.pack), size, k)
    costs = {i: cost for i in range(e)} if cost else {}
    return Contextual(
        mode, History(layers, e), k, indexes, costs, Planner(1, size, 1), 100
    )


def worker(root: Path, mode: str, mini: bool) -> None:
    torch = import_module("torch")
    torch.set_num_threads(1)
    torch.use_deterministic_algorithms(True)
    if mode == "calibrate":
        source = root / "tiny" if mini else state_root() / REVISION
        p = pack(source, root / "pack", "tiny" if mini else REVISION, copy=mini)
        (root / "costs.json").write_text(json.dumps(calibrate(p)))
        return
    out = []
    engine: Native
    for name in CASES:
        ids = tokens(EXAMPLES[name], mini)
        probe = Sampler(2**31 if mini else 10 * 1024**3)
        probe.thread.start()
        control = None
        try:
            if mode == "native":
                engine = Native(miniature=mini, eos=())
            else:
                engine = paged(
                    root,
                    mini,
                    (4 if mini else 32) if mode == "full" else (2 if mini else 8),
                    mode == "full",
                )
                if mode != "full":
                    control = policy(root, engine, mode)
                    engine.dispatch.control = control
            try:
                engine.open()
                if mode == "native" and name == CASES[0]:
                    if mini:
                        engine.model.save_pretrained(
                            root / "tiny", safe_serialization=True
                        )
                    (root / "profiles.json").write_text(json.dumps(fit(engine)))
                if control:
                    control.bind(engine.model, EXAMPLES[name])
                probe.sample()
                probe.check()
                start = perf_counter_ns()
                snapshot = capture(engine, ids, False)
                elapsed = perf_counter_ns() - start
                probe.sample()
                path = root / (name + ".npz")
                if mode == "native":
                    np.savez(path, **snapshot)
                with np.load(path, allow_pickle=False) as ref:
                    parity = compare(dict(ref), snapshot)
                data = dict(
                    case=name,
                    mode=mode,
                    input_id=fingerprint(ids),
                    elapsed_ns=elapsed,
                    parity=parity,
                    outputs=[
                        int(v) for key, v in snapshot.items() if key.endswith(".token")
                    ],
                    routes={
                        key: v.tolist()
                        for key, v in snapshot.items()
                        if key.endswith(".ids")
                    },
                    peak_rss=max(probe.peaks.values()),
                )
                if isinstance(engine, Paged):
                    d = engine.dispatch
                    data.update(
                        capacity=engine.pool.limit,
                        expert_bytes=engine.pool.usage(),
                        peak_pool=engine.pool.peak,
                        reads=engine.store.stats.logical_bytes,
                        loads=engine.pool.copies,
                        calls=len(d.work),
                        executed=sum(w.pairs for w in d.work),
                    )
                else:
                    data.update(
                        expert_bytes=sum(
                            t.untyped_storage().nbytes()
                            for key, t in engine.model.named_parameters()
                            if "input_linear" in key or "output_linear" in key
                        )
                    )
                if control:
                    data.update(
                        wait_ns=control.wait_ns,
                        decision_ns=sum(r.elapsed_ns for r in control.decisions),
                        empty_ns=sum(r.empty_ns for r in control.decisions),
                        predicted=sum(len(r.choices) for r in control.decisions),
                        prefetch_bytes=sum(t.size for t in control.log),
                        used=sum(t.first is not None for t in control.log),
                        degraded=bool(control.failed),
                    )
                out.append(data)
            finally:
                engine.close()
        finally:
            probe.stop.set()
            probe.thread.join()
    (root / f"{mode}.json").write_text(json.dumps(out))


def validate(rows: list[dict[str, Any]]) -> bool:
    if len(rows) != len(CASES) * len(MODES):
        return False
    for name in CASES:
        arms = {r["mode"]: r for r in rows if r["case"] == name}
        if set(arms) != set(MODES):
            return False
        ref = arms["native"]
        for mode, row in arms.items():
            if not row["parity"]["exact"] or row.get("degraded"):
                return False
            if any(row[key] != ref[key] for key in ("input_id", "outputs", "routes")):
                return False
            if mode != "native" and (
                min(row["calls"], row["loads"], row["reads"]) < 1
                or row["peak_pool"] > row["capacity"]
            ):
                return False
        if len({arms[m]["capacity"] for m in MODES[2:]}) != 1:
            return False
    return True


def run(mini: bool = True) -> dict[str, Any]:
    if not mini and psutil.virtual_memory().available < granite()["total"]:
        return dict(status="blocked_external", reason="RAM para referência FP32")
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        rows = []
        for variant in ("native", "calibrate", *MODES[1:]):
            subprocess.run(
                [sys.executable, __file__, "--worker", tmp, variant, str(int(mini))],
                check=True,
                timeout=1800,
            )
            if variant != "calibrate":
                rows.extend(json.loads((root / f"{variant}.json").read_text()))
        return dict(
            status="pass" if validate(rows) else "fail",
            source="synthetic" if mini else "live_model",
            device="cpu",
            dtype="fp32",
            threads=1,
            diagnostic=True,
            rows=rows,
        )


if __name__ == "__main__":
    if sys.argv[1:2] == ["--worker"]:
        worker(Path(sys.argv[2]), sys.argv[3], bool(int(sys.argv[4])))
    else:
        parser = argparse.ArgumentParser()
        parser.add_argument("--real", action="store_true")
        parser.add_argument("--cuda", action="store_true")
        parser.add_argument("--output", type=Path)
        args = parser.parse_args()
        if args.cuda:
            if import_module("torch").cuda.is_available():
                sys.exit(
                    subprocess.call(
                        [
                            sys.executable,
                            "-m",
                            "pytest",
                            "tests/test_cuda.py",
                            "--with-cuda",
                            "-rs",
                        ]
                    )
                )
            print(
                json.dumps(dict(status="blocked_external", reason="CUDA indisponível"))
            )
            sys.exit(0)
        report = run(not args.real)
        if args.output:
            with args.output.open("x", encoding="utf-8") as handle:
                json.dump(report, handle)
        print(report["status"])
        for record in report.get("rows", []):
            print(
                {
                    key: v
                    for key, v in record.items()
                    if key not in ("routes", "input_id", "parity")
                }
            )
        sys.exit(int(report["status"] == "fail"))
