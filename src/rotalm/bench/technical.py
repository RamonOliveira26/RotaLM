"""Ensaios técnicos em CPU. Cada célula abre um motor novo."""

from collections import Counter
from contextlib import nullcontext
from importlib import import_module
import json
from pathlib import Path
from statistics import mean, stdev
from time import perf_counter_ns as now
from typing import Any
import psutil
from rotalm.bench.unit import prepare
from rotalm.bench.parity import paged
from rotalm.bench.profiles import tokens, policy, CAL
from rotalm.config.schema import Settings
from rotalm.core.hardware import granite
from rotalm.core.identity import fingerprint
from rotalm.model.tokenize import EXAMPLES
from rotalm.model.backend import Capabilities, GenerationRequest
from rotalm.runtime.native import Native
from rotalm.runtime.trace import Route, observe
from rotalm.runtime.sparse_execution import SparseDispatcher
from rotalm.policy.context import Encoder
from rotalm.policy.context_gate import Gate, FrozenTable
from rotalm.policy.least_stale import compare_groups

Row = dict[str, Any]
CASES = ("email-pt", "python-pt")
MODES = ("native", "lru", "fixed", "contextual", "mass")


def setup(root: Path, mini: bool) -> None:
    required = 512 * 1024**2 if mini else granite()["total"]
    if psutil.virtual_memory().available < required:
        raise MemoryError(f"blocked_external RAM < {required}")
    torch = import_module("torch")
    torch.set_num_threads(1)
    torch.use_deterministic_algorithms(True)
    prepare(root, mini)


def cell(
    root: Path,
    mini: bool,
    case: str,
    mode: str,
    *,
    trace: bool = True,
    warm: bool = False,
    forced: bool = False,
    tau: float = 0.5,
    length: int = 3,
    table: FrozenTable | None = None,
    quality: bool = False,
) -> Row:
    text = EXAMPLES[case]
    ids = tokens(text, mini)
    rows: list[Route] = []
    slots = 2 if mini else 8
    native = mode == "native"
    select = mode in ("mass", "conditional")
    if mode == "conditional" and not table:
        raise ValueError("Tabela de calibração obrigatória")
    engine: Any = Native(miniature=mini, eos=()) if native else paged(root, mini, slots)
    start = now()
    try:
        if not native:
            ctl = policy(
                root, engine, mode if mode in ("observe", "contextual") else "lru"
            )
            if select:
                signal = Encoder().encode(text)
                cfg = Settings(
                    mode="instrumented",
                    source="synthetic" if mini else "live_model",
                    layers=2 if mini else 24,
                    experts=4 if mini else 32,
                    top_k=2 if mini else 8,
                    capacity=slots,
                    experimental=True,
                    execution="conditional" if mode == "conditional" else "mass",
                    tau=tau,
                )
                d = engine.dispatch
                engine.dispatch = SparseDispatcher(
                    d,
                    cfg,
                    Gate(d.revision, table),
                    "+".join(signal.labels),
                    signal.confidence,
                )
                engine.capabilities = Capabilities(True, True, True, True)
            engine.dispatch.control = ctl
        if quality and not forced:
            engine.eos = None
        engine.open()
        if warm:
            list(
                engine.stream(
                    GenerationRequest(tokens(CAL[0], mini), 2, dispatch=not native)
                )
            )
            start = now()
        work = len(engine.dispatch.work) if not native else 0
        before = 0 if native else engine.store.stats.logical_bytes
        logged = 0 if native else len(ctl.log)
        if not native:
            if mode == "fixed":
                calibration = json.loads((root / "profiles.json").read_text())
                for i in range(ctl.trace.layers):
                    counts = Counter(
                        int(e)
                        for r in calibration
                        if r["layer"] == i
                        for e in r["experts"]
                    )
                    ctl.plan(i, [j for j, n in counts.most_common(1)])
            ctl.bind(engine.model, text)
        stamps = []
        out = []
        with observe(engine.model, rows.extend) if trace else nullcontext():
            for ev in engine.stream(
                GenerationRequest(ids, length, dispatch=not native, selection=select)
            ):
                stamps.append(now())
                out.append(ev.token)
                if forced and not ev.reason:
                    engine.generated[-1] = ids[len(out) % len(ids)]
        memory = psutil.Process().memory_info()
        route = [(r.step, r.layer, r.experts) for r in rows]
        result: Row = dict(
            case=case,
            mode=mode,
            warm=warm,
            diagnostic=trace,
            forced=forced,
            ttft_ns=stamps[0] - start,
            tpot_ns=(stamps[-1] - stamps[0]) / (len(out) - 1) if len(out) > 1 else None,
            total_ns=stamps[-1] - start,
            output=fingerprint(out),
            tokens=len(out),
            routes=fingerprint(route) if trace else None,
            peak_bytes=getattr(memory, "peak_wset", None),
            rss=memory.rss,
        )
        if quality and not forced and not mini:
            from rotalm.data.tasks import tasks, grade
            from rotalm.model.tokenize import local_tokenizer

            identifier = {"email-pt": "writing-00-a", "python-pt": "mixed-00-a"}[case]
            answer = local_tokenizer().decode(out, skip_special_tokens=True)
            score = grade(next(t for t in tasks() if t.id == identifier), answer)
            result.update(
                quality=score.value,
                human_required=score.review,
                format_ok=score.format_ok,
            )
        if native and route:
            result["literature"] = compare_groups(
                route, [slots, slots * (2 if mini else 24)]
            )
        if not native:
            result.update(
                pairs=sum(w.pairs for w in engine.dispatch.work[work:]),
                read_bytes=engine.store.stats.logical_bytes - before,
                decision_ns=sum(x.elapsed_ns for x in ctl.decisions),
                waste=sum(t.size for t in ctl.log[logged:] if t.first is None),
                failed=ctl.failed,
                limit=engine.pool.limit,
            )
        return result
    finally:
        engine.close()


def pilot(root: Path, mini: bool) -> Row:
    start = now()
    setup(root, mini)
    rows = []
    for case in CASES:
        for rep in range(2):
            for mode in MODES if not rep else reversed(MODES):
                rows.append(dict(rep=rep, **cell(root, mini, case, mode)))
    family = {}
    for case in CASES:
        sample = [
            r["total_ns"] for r in rows if r["case"] == case and r["mode"] == "lru"
        ]
        family[case] = dict(
            mean_ns=mean(sample), sd_ns=stdev(sample), cv=stdev(sample) / mean(sample)
        )
    return dict(
        source="tiny-17" if mini else "granite",
        calibration=fingerprint(CAL),
        family=family,
        rows=rows,
        failures=sum(bool(r.get("failed")) for r in rows),
        rss_max=max(r["rss"] for r in rows),
        elapsed_ns=now() - start,
    )
