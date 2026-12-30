import pytest
from rotalm.policy.search_exact import Corpus, Exact, Profile, unit
from rotalm.policy.search_index import Indexed


def corpus(n):
    meta = Corpus("control", "v1", n + 5, 4, 0, "decode", 1, "split", 0)
    profiles = tuple(
        Profile(
            f"{i:03}",
            unit(((0, 1.0), (i % 4 + 1, 2.0), (i + 5, 1.0)), n + 5),
            tuple(float(j == i % 4) for j in range(4)),
            1,
        )
        for i in range(n)
    )
    return meta, profiles


@pytest.mark.parametrize("n", [8, 64, 256])
def test_bench(n):
    meta, profiles = corpus(n)
    exact = Exact(meta, profiles)
    index = Indexed(meta, profiles, cap=16)
    elapsed = cost = shared = covered = 0
    for i in range(32):
        vector = profiles[i % n].vector
        a = exact.query(vector, meta, 2)
        b = index.query(vector, meta, 2)
        shared += len({k for k, _ in a.neighbors} & {k for k, _ in b.neighbors})
        covered += int(max(range(4), key=lambda j: b.probabilities[j]) == i % 4)
        elapsed += a.duration_ns
        cost += b.duration_ns
    print(
        n,
        shared / 64,
        covered / 32,
        elapsed,
        cost,
        index.build_ns,
        index.bytes,
        index.fallback_rate,
    )
    assert shared == 64 and covered == 32
    assert index.query(((0, 1.0),), meta, 1).fallback


def test_restore(tmp_path):
    meta, profiles = corpus(8)
    index = Indexed(meta, profiles, small=0)
    path = tmp_path / "index.json"
    digest = index.save(path)
    other = Indexed.restore(path, meta, digest)
    assert (
        other.query(((1, 1.0),), meta, 2).neighbors
        == index.query(((1, 1.0),), meta, 2).neighbors
    )
    path.write_bytes(path.read_bytes()[:-3])
    with pytest.raises(ValueError):
        Indexed.restore(path, meta, digest)
    assert not Indexed(meta, ()).query((), meta, 1).neighbors
