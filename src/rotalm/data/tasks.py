"""Rubrica v1. Avaliação local sem execução de código."""

import ast
from dataclasses import dataclass
import json
from math import isfinite
import re
from typing import Any
from rotalm.core.identity import fingerprint
from rotalm.data.splits import Item, Split, normalize, split
from rotalm.data.task_bank import WRITING, SUMMARY, MATH, PYTHON, STRUCTURED, MIXED

BANK = {
    "writing": WRITING,
    "summary": SUMMARY,
    "math": MATH,
    "python": PYTHON,
    "json": STRUCTURED,
    "mixed": MIXED,
}


@dataclass(frozen=True)
class Task:
    id: str
    family: str
    category: str
    prompt: str
    key: Any
    variant: str


def tasks() -> list[Task]:
    result = []
    for label, entries in BANK.items():
        for i, (body, key) in enumerate(entries):
            family = f"{label}-{i:02}"
            if label == "writing":
                body += " Use até 70 palavras."
            if label == "summary":
                body = (
                    "Resuma em até 35 palavras os fatos principais do texto a seguir. "
                    + body
                )
            if label == "python":
                body = (
                    "Leia o código Python e indique os dois números impressos.\n" + body
                )
            if label in ("python", "math"):
                body += "\nResponda somente com os dois valores na ordem pedida, separados por espaço."
            if label == "json":
                body = (
                    "Responda somente com um objeto JSON e as chaves indicadas. " + body
                )
            for version, lead in [
                ("a", ""),
                (
                    "b",
                    "Atenda ao pedido abaixo com precisão e sem comentários adicionais.\n",
                ),
            ]:
                result.append(
                    Task(
                        f"{family}-{version}", family, label, lead + body, key, version
                    )
                )
    return result


def partition(seed: int = 17) -> Split:
    return split(
        [
            (
                Item(
                    t.id,
                    t.family,
                    t.variant,
                    "pt",
                    t.category,
                    "rotalm-v1",
                    fingerprint(normalize(t.prompt)),
                ),
                t.prompt,
            )
            for t in tasks()
        ],
        seed,
    )


@dataclass(frozen=True)
class Score:
    value: float
    format_ok: bool
    checks: tuple[bool, ...]
    review: bool = False


def _unique(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    if len(pairs) != len(dict(pairs)):
        raise ValueError("Campo duplicado")
    return dict(pairs)


def _syntax(text: str) -> tuple[bool, ...]:
    code = text.split("```python", 1)[-1].split("```", 1)[0]
    try:
        tree = ast.parse(code.strip())
    except (SyntaxError, ValueError, RecursionError):
        return (False,) * 4
    functions = [
        n
        for n in tree.body
        if isinstance(n, ast.FunctionDef)
        and n.name == "unicos"
        and len(n.args.args) == 1
    ]
    if not functions:
        return (False,) * 4
    return (
        True,
        any(isinstance(n, ast.Return) for n in ast.walk(functions[0])),
        not any(isinstance(n, (ast.Import, ast.ImportFrom)) for n in ast.walk(tree)),
        bool(re.search(r"\[3,\s*1,\s*2\]", text)),
    )


def grade(task: Task, text: str) -> Score:
    raw = text.strip()
    code = task.family == "mixed-00"
    if not raw or len(raw) > 32768:
        return Score(0.0, False, (), code)
    checks: tuple[bool, ...]
    valid = True
    if task.category in ("math", "python"):
        numbers = raw.split()
        valid = len(numbers) == 2 and all(
            re.fullmatch(r"[-+]?\d+(?:[.,]\d+)?", s) for s in numbers
        )
        if not valid:
            return Score(0.0, False, ())
        values = [float(s.replace(",", ".")) for s in numbers]
        checks = tuple(
            isfinite(x) and abs(x - y) <= 1e-6
            for x, y in zip(values, task.key, strict=True)
        )
    elif task.category == "json":
        try:
            data = json.loads(raw, object_pairs_hook=_unique)
        except (ValueError, RecursionError):
            return Score(0.0, False, ())
        if not isinstance(data, dict) or set(data) != set(task.key):
            return Score(0.0, False, ())
        checks = tuple(
            json.dumps(data[k]) == json.dumps(v) for k, v in task.key.items()
        )
    elif code:
        checks = _syntax(raw)
        valid = checks[0]
    else:
        limit = {"summary": 35, "writing": 70}.get(task.category)
        valid = limit is None or len(raw.split()) <= limit
        checks = tuple(normalize(k) in normalize(raw) for k in task.key)
    return Score(100 * sum(checks) / len(checks) if valid else 0.0, valid, checks, code)


# Não alterar retroativamente partições salvas. Excluir famílias expostas.
DEVELOPMENT = frozenset(
    {
        "email-pt",
        "python-pt",
        "misto-pt",
        "python-var",
        "ambiguo-pt",
        "writing-00",
        "mixed-00",
        "summary-00",
        "python-00",
        "math-00",
        "json-00",
    }
)


def eligible(seed: int = 17) -> frozenset[str]:
    return frozenset(
        key
        for key in partition(seed).ids("test")
        if key.rsplit("-", 1)[0] not in DEVELOPMENT
    )
