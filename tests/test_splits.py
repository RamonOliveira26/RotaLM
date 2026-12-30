import pytest
from rotalm.core.identity import fingerprint
from rotalm.data.splits import Item, split, normalize


def item(i, f, text, lang="pt"):
    return Item(
        str(i), str(f), str(i), lang, "code", "synthetic", fingerprint(normalize(text))
    ), text


def test_split(tmp_path):
    records = [
        item(1, 1, "Escreva uma função Python"),
        item(2, 1, "Write a Python function", "en"),
        item(3, 1, "Escreva uma função Python!"),
        item(4, 2, "Some os itens"),
        item(5, 3, "Conte linhas"),
        item(6, 4, "Calcule a média"),
    ]
    plan = split(records, 12)
    assert plan.digest == split(records[::-1], 12).digest
    assert ("1", "3") in plan.review
    assert len({p for i, p in plan.entries if i.family == "1"}) == 1
    assert len({i.family for i, p in split(records, 12, 3).entries}) == 3
    parts = [
        {i.family for i, p in plan.entries if p == s}
        for s in ["calibration", "validation", "test"]
    ]
    assert sum(map(len, parts)) == len(set.union(*parts)) == 4
    plan.allow_training(set(plan.ids("calibration")))
    with pytest.raises(ValueError, match="calibração"):
        plan.allow_training(set(plan.ids("test")))
    with pytest.raises(ValueError, match="três"):
        split(records[:4], 1)
    with pytest.raises(ValueError, match="Duplicata"):
        split(records + [item(9, 3, "  SOME os itens")], 12)
    path = tmp_path / "split.json"
    plan.save(path)
    assert "Python" not in path.read_text()
    with pytest.raises(FileExistsError):
        plan.save(path)
