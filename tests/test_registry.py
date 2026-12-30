import hashlib
from contextlib import contextmanager
from io import BytesIO
from types import SimpleNamespace
import pytest
from rotalm.core.errors import DomainError
from rotalm.model import registry as r


@pytest.fixture
def sample(tmp_path, monkeypatch):
    folder = tmp_path / "source"
    folder.mkdir()
    payload = b"test-only"
    (folder / "model.safetensors").write_bytes(payload)
    monkeypatch.setattr(
        r,
        "FILES",
        {"model.safetensors": (len(payload), hashlib.sha256(payload).hexdigest())},
    )
    return tmp_path / "state", folder


def test_local(sample, monkeypatch):
    root, local = sample
    monkeypatch.setattr(r, "urlopen", lambda *args, **kw: pytest.fail("rede"))
    expected = r.prepare(root, local)
    assert r.verify(root) == r.prepare(root) == expected
    folder = root / r.REVISION
    (folder / "unknown.py").touch()
    with pytest.raises(DomainError):
        r.verify(root)
    (folder / "unknown.py").unlink()
    (folder / "model.safetensors").write_bytes(b"bad-hash!")
    with pytest.raises(DomainError):
        r.verify(root)


def test_resume(sample, monkeypatch):
    root, local = sample
    offsets = []

    @contextmanager
    def interrupt(name, start, folder):
        offsets.append(start)
        yield BytesIO(b"test" if start == 0 else b"-only"), start

    monkeypatch.setattr(r, "_source", interrupt)
    with pytest.raises(DomainError):
        r.prepare(root)
    assert not (root / r.REVISION).exists()
    assert r.prepare(root) == r.verify(root)
    assert offsets == [0, 4]


def test_limits(sample, monkeypatch):
    root, local = sample
    with pytest.raises(DomainError):
        r.prepare(root, local / "missing")
    (local / "model.safetensors").write_bytes(b"bad-hash!")
    with pytest.raises(DomainError, match="integridade"):
        r.prepare(root, local)
    monkeypatch.setattr(r.shutil, "disk_usage", lambda _: SimpleNamespace(free=1))
    with pytest.raises(DomainError, match="indisponível"):
        r.prepare(root, local)
    assert not (root / r.REVISION).exists()


@pytest.mark.model
def test_granite_installed():
    assert r.verify(r.state_root())["revision"] == r.REVISION


def test_cache_and_altered_manifest(sample, monkeypatch):
    root, folder = sample
    cache = folder / "snapshots" / r.REVISION
    cache.mkdir(parents=True)
    (folder / "model.safetensors").rename(cache / "model.safetensors")
    monkeypatch.setattr(r, "urlopen", lambda *a, **kw: pytest.fail("rede"))
    r.prepare(root, folder)
    (root / r.REVISION / "manifest.json").write_bytes(b"{}")
    with pytest.raises(DomainError):
        r.verify(root)


@pytest.mark.parametrize(
    ("response_status", "offset", "ok"),
    [(200, 0, True), (206, 4, True), (206, 3, False)],
)
def test_http_range(sample, monkeypatch, response_status, offset, ok):
    root, _ = sample
    staging = root / (r.REVISION + ".partial")
    staging.mkdir(parents=True)
    (staging / "model.safetensors").write_bytes(b"test")

    class Response(BytesIO):
        status = response_status
        headers = {"Content-Range": f"bytes {offset}-8/9"}

        def geturl(self):
            return r.ORIGIN

    def urlopen(request, timeout):
        assert request.get_header("Range") == "bytes=4-"
        assert r.REVISION in request.full_url
        return Response(b"test-only"[offset:])

    monkeypatch.setattr(r, "urlopen", urlopen)
    if ok:
        assert r.prepare(root) == r.verify(root)
    else:
        with pytest.raises(DomainError):
            r.prepare(root)
        assert not (root / r.REVISION).exists()
