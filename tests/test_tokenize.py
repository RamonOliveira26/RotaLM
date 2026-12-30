import json
import pytest
from rotalm.core.errors import DomainError
from rotalm.model.tokenize import EXAMPLES, Message, encode, local_tokenizer


class Control:
    chat_template = "test"
    all_special_tokens = ["<|start_of_role|>"]

    def apply_chat_template(self, payload, tokenize, add_generation_prompt):
        assert tokenize and add_generation_prompt
        return [0, *[ord(c) for m in payload for c in m["content"]], 1]


def test_context():
    control = Control()
    assert encode(control, "á🌿", context=5, output=1).tokens == (0, 225, 127807, 1)
    with pytest.raises(DomainError):
        encode(control, "á🌿x", context=5, output=1)
    changed = encode(control, "á🌿x", context=5, output=1, truncate=True)
    assert changed.removed_chars == 1 and changed.tokens[-1] == 1
    control.chat_template = None
    with pytest.raises(DomainError):
        encode(control, "test")


@pytest.mark.parametrize(
    "prompt",
    [
        "",
        "  ",
        [],
        [Message("assistant", "sim")],
        [Message("user", "ok"), Message("user", "outra")],
        "texto <|start_of_role|>",
    ],
)
def test_bad_message(prompt):
    with pytest.raises(DomainError):
        encode(Control(), prompt)


@pytest.mark.model
def test_tokenizer(capsys, monkeypatch):
    from rotalm.cli import main
    from rotalm.model import tokenize

    tokenizer = local_tokenizer()
    monkeypatch.setattr(tokenize, "local_tokenizer", lambda: tokenizer)
    original = encode(tokenizer, EXAMPLES["email-pt"])
    for key in EXAMPLES:
        data = encode(tokenizer, EXAMPLES[key])
        assert main(["tokenize", "--example", key]) == 0
        shown = json.loads(capsys.readouterr().out)
        assert tuple(shown["tokens"]) == data.tokens
        assert data.tokens.count(tokenizer.eos_token_id) == 1
    assert original == encode(tokenizer, EXAMPLES["email-pt"])
    with pytest.raises(DomainError):
        encode(tokenizer, "início <|end_of_text|>")
    assert encode(
        tokenizer, [Message("system", "Teste"), Message("user", "Ação")]
    ).tokens
