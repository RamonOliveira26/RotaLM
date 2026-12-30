"""Avaliação posterior em pares. Nunca executa respostas."""

from collections import Counter, defaultdict
from dataclasses import dataclass
from random import Random
from statistics import fmean
from typing import Any, Literal
from rotalm.data.tasks import Task, grade
from rotalm.core.identity import fingerprint


@dataclass(frozen=True)
class Answer:
    task_id: str
    arm: str
    text: str | None
    end: Literal["eos", "length", "failed", "cancelled"]
    elapsed_ns: int
    private: bool = False
    retain: bool = False

    def __post_init__(self) -> None:
        if (
            not self.arm
            or self.elapsed_ns < 0
            or self.end not in ("failed", "cancelled", "length", "eos")
            or (self.text is None) != (self.end in ("failed", "cancelled"))
        ):
            raise ValueError("Registro de resposta inválido")


def paired(
    bank: list[Task], rows: list[Answer], reference: str, variant: str
) -> dict[str, Any]:
    tasks = {t.id: t for t in bank}
    arms = (reference, variant)
    pairs = {(r.task_id, r.arm): r for r in rows}
    if (
        not tasks
        or len(tasks) != len(bank)
        or reference == variant
        or len(pairs) != len(rows)
        or set(pairs) != {(i, a) for i in tasks for a in arms}
    ):
        raise ValueError("Pareamento incompleto ou duplicado")
    report: dict[str, Any] = {}
    for arm in arms:
        scores: dict[str, float | None] = {}
        classes: dict[str, list[float]] = defaultdict(list)
        counts: Counter[str] = Counter()
        cost = 0
        for key, task in tasks.items():
            row = pairs[key, arm]
            cost += row.elapsed_ns
            counts[row.end] += 1
            if row.text is None:
                scores[key] = None
                continue
            result = grade(task, row.text)
            if not row.text.strip():
                counts["empty"] += 1
            elif not result.format_ok:
                counts["invalid_format"] += 1
            scores[key] = result.value
            classes[task.category].append(result.value)
        means = {label: fmean(values) for label, values in classes.items()}
        macro = fmean(means.values()) if None not in scores.values() else None
        report[arm] = dict(
            scores=scores,
            observed_classes=means,
            macro=macro,
            counts=dict(counts),
            cost_ns=cost,
        )
    ref, var = report[reference]["macro"], report[variant]["macro"]
    return dict(
        arms=report,
        loss=None if ref is None or var is None else ref - var,
        cost_delta_ns=report[variant]["cost_ns"] - report[reference]["cost_ns"],
        reference_informative=ref is not None and ref > 0,
        human=None,
    )


def blind(
    task: Task, rows: list[Answer], seed: int
) -> tuple[list[dict[str, str]], dict[str, str]]:
    if (
        len(rows) < 2
        or len(set(r.arm for r in rows)) != len(rows)
        or any(
            r.task_id != task.id or r.text is None or (r.private and not r.retain)
            for r in rows
        )
    ):
        raise ValueError("Revisão sem permissão ou incompleta")
    order = sorted(rows, key=lambda r: r.arm)
    Random(fingerprint([seed, task.id])).shuffle(order)
    key = {}
    forms = []
    for i, row in enumerate(order):
        label = f"R{i + 1}"
        key[label] = row.arm
        forms.append(
            dict(
                id=label,
                prompt=task.prompt,
                answer=row.text or "",
                rubric="Atribua até 50 por correção, 30 por cumprimento das restrições e 20 por clareza. Não execute código.",
            )
        )
    return forms, key


def consensus(votes: dict[str, dict[str, int]], ids: set[str]) -> dict[str, Any] | None:
    if not votes:
        return None
    if (
        len(votes) < 2
        or not ids
        or any(
            set(ballot) != ids
            or any(type(v) is not int or not 0 <= v <= 100 for v in ballot.values())
            for ballot in votes.values()
        )
    ):
        raise ValueError("Votos incompletos ou inválidos")
    results = {}
    for key in sorted(ids):
        values = [ballot[key] for ballot in votes.values()]
        gap = max(values) - min(values)
        results[key] = dict(
            gap=gap, review=gap > 20, score=fmean(values) if gap <= 20 else None
        )
    return results
