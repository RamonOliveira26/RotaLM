import subprocess


def test_repository_rules():
    private = [
        "models/a",
        "a.safetensors",
        ".env.local",
        "state/x.db",
        "x.jsonl",
        "campaigns/a",
        "private/notes.txt",
        "auth.key",
        "x.parquet",
    ]
    public = ["examples/public/manual.jsonl", "tests/test_repository.py"]
    result = subprocess.run(
        ["git", "check-ignore", "--no-index", *private, *public],
        capture_output=True,
        text=True,
        check=True,
    )
    assert result.stdout.splitlines() == private
