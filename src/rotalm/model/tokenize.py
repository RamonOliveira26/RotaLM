"""Entradas públicas e enquadramento das mensagens antes da geração."""

from collections.abc import Sequence
from dataclasses import dataclass
from importlib import import_module
import json
from typing import Any, Literal

from rotalm.core.errors import DomainError
from rotalm.model.registry import state_root, verify, REVISION

EXAMPLES = {
    "email-pt": "Escreva um e-mail de até 70 palavras para a equipe. Transfira a reunião de terça-feira para quinta-feira às 14h, mantenha a mesma sala e peça confirmação. Não invente data, sala ou justificativa.",
    "email-var": "Redija um email breve à equipa para mudar a reunião de terça para quinta às 14 horas, na mesma sala. Solicite confirmação.",
    "python-pt": "Escreva uma função Python chamada unicos que recebe uma lista de inteiros e devolve os valores sem repetição na ordem da primeira ocorrência. Inclua o resultado esperado para [3, 1, 3, 2, 1]. Não use bibliotecas externas.",
    "python-var": "Em Python, implemente unicos para remover duplicados de inteiros na ordem de aparição, sem dependências. Mostre o resultado para [3,1,3,2,1].",
    "misto-pt": "Redija uma mensagem curta à equipe explicando por que a função unicos preserva a primeira ocorrência. Depois mostre o resultado para [4, 4, 0, 4, 2]. Não execute código.",
    "ambiguo-pt": "Deixe isso mais claro.",
}


@dataclass(frozen=True)
class Message:
    role: Literal["system", "user", "assistant"]
    content: str


@dataclass(frozen=True)
class Encoding:
    tokens: tuple[int, ...]
    reserved: int
    removed_chars: int


def local_tokenizer() -> Any:
    root = state_root()
    verify(root)
    try:
        tokenizer = import_module("transformers").AutoTokenizer.from_pretrained(
            root / REVISION,
            local_files_only=True,
            trust_remote_code=False,
            use_fast=True,
        )
    except (ImportError, OSError, ValueError) as exc:
        raise DomainError("RESOURCE", private=exc) from exc
    if not tokenizer.chat_template or len(tokenizer) != 49155:
        raise DomainError("INTEGRITY")
    return tokenizer


def encode(
    tokenizer: Any,
    prompt: str | Sequence[Message],
    *,
    context: int = 4096,
    output: int = 16,
    truncate: bool = False,
) -> Encoding:
    if not getattr(tokenizer, "chat_template", None):
        raise DomainError("INTEGRITY")
    messages = [Message("user", prompt)] if isinstance(prompt, str) else list(prompt)
    if (
        not messages
        or len(messages) > 64
        or type(context) is not int
        or type(output) is not int
        or not 0 < output < context <= 4096
    ):
        raise DomainError("CONFIG")
    expected = "user"
    payload = []
    for i, m in enumerate(messages):
        if (
            not isinstance(m, Message)
            or not isinstance(m.content, str)
            or not m.content.strip()
            or len(m.content) > 65536
            or any(s and s in m.content for s in tokenizer.all_special_tokens)
        ):
            raise DomainError("CONFIG")
        if m.role == expected:
            expected = "assistant" if m.role == "user" else "user"
        elif not (i == 0 and m.role == "system"):
            raise DomainError("CONFIG")
        payload.append({"role": m.role, "content": m.content})
    if expected != "assistant":
        raise DomainError("CONFIG")

    def frame() -> tuple[int, ...]:
        return tuple(
            tokenizer.apply_chat_template(
                payload, tokenize=True, add_generation_prompt=True
            )
        )

    ids = frame()
    budget = context - output
    if len(ids) <= budget:
        return Encoding(ids, output, 0)
    if not truncate:
        raise DomainError("CONFIG")
    # Refaça o enquadramento a cada corte para preservar papéis e caracteres completos.
    original = messages[-1].content
    lo, hi = 1, len(original) - 1
    best = None
    while lo <= hi:
        mid = (lo + hi) // 2
        payload[-1]["content"] = original[:mid]
        candidate = frame()
        if len(candidate) <= budget:
            if original[:mid].strip():
                best = Encoding(candidate, output, len(original) - mid)
            lo = mid + 1
        else:
            hi = mid - 1
    if best is None:
        raise DomainError("CONFIG")
    return best


def preview(example: str, output: int, truncate: bool) -> int:
    try:
        result = encode(
            local_tokenizer(), EXAMPLES[example], output=output, truncate=truncate
        )
        print(
            json.dumps(
                {
                    "example": example,
                    "tokens": result.tokens,
                    "reserved": output,
                    "removed_chars": result.removed_chars,
                }
            )
        )
        return 0
    except DomainError as exc:
        print(json.dumps(exc.public()))
        return exc.status
