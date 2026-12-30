"""Trabalhador interno de uma única condição e um único exemplo."""

import sys
import json
import os
from pathlib import Path
from typing import Any
from time import perf_counter_ns
from contextlib import nullcontext
from rotalm.core.identity import fingerprint
from rotalm.bench.protocol import Study
from rotalm.bench.timing import Timing


def simulation(
    study: Study, case: str, arm: str, warm: int, seed: int
) -> dict[str, Any]:
    from rotalm.replay.engine import Budget, Replay
    from rotalm.bench.transfers import simulated

    groups = {
        "email-pt": ((0, 1), (1, 2), (2, 1), (3, 0)),
        "python-pt": ((2, 1), (3, 1), (2, 0), (2, 3)),
    }[case]
    engine = Replay(Budget(study.settings.capacity), seed=seed)
    for _ in range(warm):
        engine.step(0, (3, 2))
    timeline = Timing()
    timeline.mark("accepted")
    predictions = 0
    if arm == "B" and study.settings.policy == "contextual":
        with timeline.region("decision"):
            candidate = 0 if case == "email-pt" else 2
            if engine.reserve(0, candidate):
                engine.complete(0, candidate)
                predictions += 1
    details = []
    samples = []
    for i, group in enumerate(groups):
        samples.append(engine.step(0, group))
        if study.detailed:
            from dataclasses import asdict

            details.append(asdict(samples[-1]))
        timeline.mark("emitted", token=i)
    timeline.mark("finished")
    return dict(
        timing=timeline.metrics(),
        deterministic=fingerprint([groups, [r.after for r in samples]]),
        routes=fingerprint(groups),
        ids=None,
        transfers=simulated(samples),
        predicted=predictions,
        hits=sum(len(r.hits) for r in samples),
        events=details if study.detailed else None,
    )


def model(study: Study, case: str, arm: str, warm: int, seed: int) -> dict[str, Any]:
    from importlib import import_module
    from tempfile import TemporaryDirectory
    from rotalm.bench.profiles import policy
    import subprocess
    from rotalm.bench.parity import paged
    from rotalm.model.tokenize import EXAMPLES, encode, local_tokenizer
    from rotalm.model.backend import GenerationRequest
    from rotalm.runtime.trace import Route, observe
    from rotalm.runtime.sparse_execution import SparseDispatcher
    from rotalm.policy.context_gate import Gate
    from rotalm.policy.context import Encoder

    from rotalm.core.errors import DomainError
    from rotalm.model.paged_granite import Paged
    from rotalm.model.backend import Capabilities

    from rotalm.data.tasks import tasks

    torch = import_module("torch")
    torch.set_num_threads(study.threads)
    torch.manual_seed(seed)
    cfg = study.settings
    mini = cfg.source == "synthetic"
    chosen = arm == "B" and cfg.experimental
    if chosen and cfg.execution == "conditional":
        raise DomainError("CONFIG")
    text = (
        EXAMPLES[case]
        if case in EXAMPLES
        else next(t.prompt for t in tasks() if t.id == case)
    )
    clock = Timing()
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        subprocess.run(
            [
                sys.executable,
                "-m",
                "rotalm.bench.unit",
                "--prepare",
                str(root),
                str(int(mini)),
            ],
            check=True,
            timeout=study.timeout_s,
        )
        engine: Paged = paged(root, mini, cfg.capacity or 1)
        if (
            len(engine.inspect().layers) != cfg.layers
            or engine.inspect().layers[0].top_k != cfg.top_k
        ):
            raise DomainError("CONFIG")
        control = policy(root, engine, cfg.policy if arm == "B" else "lru")
        control.prepare(engine.dispatch)
        try:
            if not warm:
                clock.mark("accepted")
            begin = perf_counter_ns()
            engine.open()
            load_ns = perf_counter_ns() - begin
            for _ in range(warm):
                prefix = (
                    (1, 2, 1)
                    if mini
                    else encode(local_tokenizer(), "Resuma a previsão de chuva.").tokens
                )
                list(engine.stream(GenerationRequest(prefix, 2)))
            if warm:
                clock.mark("accepted")
            with clock.region("tokenize"):
                ids = (
                    (1, *(3 + b % 29 for b in text.encode()[:24]))
                    if mini
                    else encode(
                        local_tokenizer(), text, output=cfg.max_new_tokens
                    ).tokens
                )
            before = engine.store.stats.logical_bytes
            original = engine.dispatch
            warmed_work = len(original.work)
            warmed_log = len(control.log)
            if chosen:
                signal = Encoder().encode(text)
                engine.dispatch = SparseDispatcher(
                    original,
                    cfg,
                    Gate(original.revision),
                    "+".join(signal.labels),
                    signal.confidence,
                )
                engine.capabilities = Capabilities(True, True, True, True)
                for layer in engine.model.model.layers:
                    layer.block_sparse_moe.dispatcher = engine.dispatch
            engine.dispatch.control = control
            control.d = engine.dispatch
            control.bind(engine.model, text)
            routes: list[Route] = []
            output = []
            request = GenerationRequest(
                ids, cfg.max_new_tokens, dispatch=True, selection=chosen
            )
            with (
                observe(engine.model, routes.extend)
                if study.detailed or cfg.mode != "timed"
                else nullcontext()
            ):
                for event in engine.stream(request):
                    output.append(event.token)
                    clock.mark("emitted", token=event.position)
            clock.mark("finished")
            route_id = fingerprint([r.experts for r in routes]) if routes else None
            return dict(
                timing=clock.metrics(),
                load_ns=load_ns,
                deterministic=fingerprint([output, route_id]),
                routes=route_id,
                ids=output,
                read_bytes=engine.store.stats.logical_bytes - before,
                decision_ns=sum(d.elapsed_ns for d in control.decisions),
                waste_bytes=sum(
                    t.size for t in control.log[warmed_log:] if t.first is None
                ),
                executed_pairs=sum(
                    w.pairs
                    for w in engine.dispatch.work[(warmed_work if not chosen else 0) :]
                ),
                events=[r.experts for r in routes] if study.detailed else None,
                degraded=bool(getattr(engine.dispatch.control, "failed", 0)),
            )
        finally:
            if engine.dispatch.control is not control:
                control.close()
            engine.close()


def worker(folder: Path, index: int, arm: str, seed: int) -> dict[str, Any]:
    manifest = json.loads((folder / "plan.json").read_bytes())
    study = Study.model_validate(manifest["plan"]["study"])
    if study.digest != manifest["sha256"] or arm not in ("A", "B"):
        raise ValueError
    pair = study.pairs()[index]
    warm = 2 if pair["cache"] == "warm" else 0
    case = pair["case"]
    action = simulation if study.settings.mode == "simulation" else model
    result = action(study, case, arm, warm, seed)
    return dict(pid=os.getpid(), case=case, arm=arm, warmups=warm, **result)


def prepare(root: Path, mini: bool) -> None:
    from rotalm.bench.profiles import fit
    from rotalm.runtime.native import Native
    from rotalm.runtime.packing import pack
    from rotalm.model.registry import state_root, REVISION
    from rotalm.bench.calibration import calibrate

    engine = Native(miniature=mini, eos=())
    try:
        engine.open()
        source = root / "tiny" if mini else state_root() / REVISION
        if mini:
            engine.model.save_pretrained(source, safe_serialization=True)
        (root / "profiles.json").write_text(json.dumps(fit(engine)))
    finally:
        engine.close()
    blocks = pack(source, root / "pack", "tiny" if mini else REVISION, copy=mini)
    (root / "costs.json").write_text(json.dumps(calibrate(blocks)))


if __name__ == "__main__":
    if sys.argv[1] == "--prepare":
        prepare(Path(sys.argv[2]), bool(int(sys.argv[3])))
        sys.exit(0)
    print(
        json.dumps(
            worker(Path(sys.argv[1]), int(sys.argv[2]), sys.argv[3], int(sys.argv[4]))
        )
    )
