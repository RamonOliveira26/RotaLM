import json
from pathlib import Path
import pytest
from rotalm.config.schema import Settings, resolve


@pytest.mark.parametrize(
    "bad",
    [
        {"unexpected": 42},
        {"seed": -1},
        {"schema_version": True},
        {"capacity": True},
        {"temperature": float("nan")},
        {"device": "cuda"},
        {"tau": 0.5},
        {"capacity": 5},
        {"k_min": 3},
        {"top_k": 5},
        {"policy": "selection"},
        {"capacity": None},
        {"budget_bytes": 1, "capacity": None, "expert_bytes": 2},
        {"device": "auto"},
        {"context": 16},
        {"precision": "fp16"},
        {"experimental": True},
    ],
)
def test_invalid(bad):
    with pytest.raises(ValueError):
        resolve(env={}, overrides=bad)


def test_priority(tmp_path):
    path = tmp_path / "config.json"
    path.write_text('{"seed": 7}')
    env = {"ROTALM_SEED": "8", "ROTALM_SECRET": "isca"}
    assert resolve(path, env={}).seed == 7
    assert resolve(path, env=env).seed == 8
    obj = resolve(path, env=env, overrides={"seed": 0})
    assert obj.seed == 0
    assert "isca" not in obj.canonical()
    assert (
        Settings.model_validate(json.loads(obj.canonical())).canonical()
        == obj.canonical()
    )
    assert Settings(policy="selection", experimental=True, tau=1, k_min=2).k_min == 2
    assert Settings(capacity=1).capacity == 1


def test_examples():
    from rotalm.policy.planner import table

    examples = {}
    for path in Path("examples").glob("*.json"):
        if path.stem.startswith("costs-"):
            assert table(path, path.stem.removeprefix("costs-"))
        else:
            examples[path.stem] = resolve(path, env={})
    assert examples["granite-cpu"].top_k == 8
    assert examples["pareado"].paired_with == "lru"
    assert examples["replay-mini"].expert_bytes == 64
