from dataclasses import replace
import pytest
from rotalm.core.identity import fingerprint
from rotalm.data.splits import Item, split, normalize
from rotalm.policy.context import Encoder, confusion


def test_rules():
    e = Encoder()
    assert e.encode("E-mail sobre Python").labels == ("writing",)
    assert e.encode("Escreva uma função em Python").labels == ("code",)
    assert e.encode("Write a function").labels == ("code",)
    assert e.encode("Mensagem com código").labels == ("writing", "code")
    assert e.encode("Resuma isso").labels == ("summary",)
    assert e.encode("Calcule 5+5").labels == ("math",)
    assert e.encode("Olá").labels == ("chat",)
    assert e.encode(None).source == "unavailable"
    assert e.encode(None, declared="chat").source == "declared"
    for text in ["", "Deixe isso mais claro"]:
        assert e.encode(text).reason and not e.encode(text).labels


def test_validation():
    records = []
    for label, base in [
        ("writing", "Redija uma carta"),
        ("code", "Implemente uma função"),
    ]:
        for i, subject in enumerate(["listas", "nomes", "datas"]):
            text = base + " sobre " + subject
            uid = label + str(i)
            records.append(
                (
                    Item(
                        uid,
                        uid,
                        "base",
                        "pt",
                        label,
                        "controle",
                        fingerprint(normalize(text)),
                    ),
                    text,
                )
            )
    plan = split(records, 17)

    def subset(part):
        return {item.id: text for item, text in records if item.id in plan.ids(part)}

    e = Encoder()
    e.fit(plan, subset("calibration"))
    for method in ("rules", "ngrams"):
        matrix = confusion(plan, subset("validation"), e, method)
        print(method, matrix)
        assert matrix == {"code": {"code": 1}, "writing": {"writing": 1}}
    altered = replace(
        plan,
        entries=tuple(
            (replace(i, label="chat") if p == "test" else i, p) for i, p in plan.entries
        ),
    )
    other = Encoder()
    other.fit(altered, subset("calibration"))
    for text in subset("test").values():
        assert (
            other.encode(text, method="ngrams").labels
            == e.encode(text, method="ngrams").labels
        )
    with pytest.raises(ValueError):
        e.fit(plan, subset("test"))
