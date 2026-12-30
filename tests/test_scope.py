import re
from pathlib import Path


def test_contracts():
    root = Path("docs/pesquisa")
    rows = (root / "matriz.md").read_text(encoding="utf-8")
    assert re.findall(r"^\| (R\d+) \| [^|]+ \| (\d+) \|", rows, re.M) == [
        (f"R{i:02}", f"{i * 8:03}") for i in range(1, 13)
    ]
    scope = (root / "escopo.md").read_text(encoding="utf-8")
    assert all(f"| H{i}" in scope for i in range(1, 4))
    assert "antes do prefill" in scope and "após o primeiro token" in scope
    assert "4 ms" in scope and "3 ms" in scope and "1 ms" in scope
    for doc in [Path("README.md"), *root.glob("*.md")]:
        for link in re.findall(r"\]\(([^)]+)\)", doc.read_text(encoding="utf-8")):
            if "://" not in link:
                assert (doc.parent / link).exists(), link
