from collections import Counter
import pytest
from rotalm.data.tasks import tasks, partition, grade


def test_bank():
    bank = tasks()
    assert len(bank) == 120 and set(Counter(t.category for t in bank).values()) == {20}
    parts = partition()
    assert [len(parts.ids(s)) for s in ("calibration", "validation", "test")] == [
        72,
        24,
        24,
    ]
    for family in {t.family for t in bank}:
        assert len({p for t, p in parts.entries if t.family == family}) == 1
    assert all(t.prompt and t.key and "gabarito" not in t.prompt for t in bank)
    assert all(
        " ".join(map(str, t.key)) not in t.prompt
        for t in bank
        if t.category in ("math", "python")
    )


@pytest.mark.parametrize(
    "family,perfect,part",
    [
        (
            "writing",
            "Confirmem a reunião de quinta às 14h na mesma sala.",
            "Quinta às 14h.",
        ),
        (
            "summary",
            "Chegaram 18 mudas por causa da chuva. O restante virá em maio.",
            "Vieram 18 mudas.",
        ),
        ("math", "2,5 7,5", "2.5 8"),
        ("python", "5 8", "5 1"),
        ("json", '{"idade":20,"nome":"Ana"}', '{"idade":21,"nome":"Ana"}'),
        (
            "mixed",
            "def unicos(itens):\n    return list(dict.fromkeys(itens))\n# [3, 1, 2]",
            "def unicos(itens):\n    pass",
        ),
    ],
)
def test_grade(family, perfect, part):
    task = next(t for t in tasks() if t.category == family)
    assert grade(task, perfect).value == 100
    assert 0 < grade(task, part).value < 100
    assert grade(task, "???").value == 0
    if family == "json":
        assert not grade(task, '{"nome":"Ana","nome":"Ana","idade":20}').format_ok
    if family == "mixed":
        assert grade(task, perfect).review
