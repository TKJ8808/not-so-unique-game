"""The model catalog (client/model_catalog.py) and its endpoints, with a fake Hugging Face."""
import hashlib
import os
import time

import httpx
import pytest

import client.model_catalog as mc

DATA = os.urandom(3 * mc.CHUNK + 1234)


class _FakeStream:
    """httpx.stream stand-in: serves DATA, honours Range, can stop early."""

    def __init__(self, cut_at=None, calls=None):
        self.cut_at, self.calls = cut_at, calls if calls is not None else []

    def __call__(self, method, url, headers=None, **kw):
        self.calls.append(dict(headers or {}))
        start = int(headers["Range"].split("=")[1].rstrip("-")) if headers and "Range" in headers else 0
        body = DATA[start:self.cut_at] if self.cut_at else DATA[start:]
        status = 206 if start else 200

        class _R:
            status_code = status

            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def iter_bytes(self, n):
                for i in range(0, len(body), n):
                    yield body[i:i + n]
        return _R()


@pytest.fixture()
def cat(tmp_path, monkeypatch):
    entry = {"id": "tiny", "name": "Tiny", "maker": "Test", "params": "1M", "repo": "x/y", "file": "tiny.gguf",
             "quant": "Q4", "size": len(DATA), "sha256": hashlib.sha256(DATA).hexdigest(), "license": "MIT",
             "speed": "fast", "about": ""}
    monkeypatch.setattr(mc, "MODELS", str(tmp_path / "models"))
    monkeypatch.setattr(mc, "CATALOG", [entry])
    monkeypatch.setattr(mc, "_BY_ID", {"tiny": entry})
    monkeypatch.setattr(mc, "_jobs", {})
    monkeypatch.setattr(mc, "_system", {"ram_gb": 16.0, "gpu": "Test GPU", "vram_gb": 8.0})
    return entry


def _wait(model_id, states=("done", "error", "cancelled")):
    for _ in range(200):
        j = mc._jobs[model_id]
        if j.state in states:
            return j
        time.sleep(0.02)
    raise AssertionError("download did not finish")


def test_download_verifies_and_installs(cat, monkeypatch):
    monkeypatch.setattr(httpx, "stream", _FakeStream())
    mc.start("tiny")
    assert _wait("tiny").state == "done"
    assert mc.installed(cat) and not os.path.exists(mc.path_of(cat) + ".part")
    m = mc.listing()["models"][0]
    assert m["installed"] and m["profile"] == "gguf:tiny.gguf" and m["fit"] == "gpu"
    with pytest.raises(RuntimeError):
        mc.start("tiny")                                     # already there


def test_interrupted_download_resumes_with_a_range(cat, monkeypatch):
    monkeypatch.setattr(httpx, "stream", _FakeStream(cut_at=mc.CHUNK + 10))
    mc.start("tiny")
    j = _wait("tiny")
    assert j.state == "error" and "resume" in j.error
    assert os.path.getsize(mc.path_of(cat) + ".part") == mc.CHUNK + 10
    calls = []
    monkeypatch.setattr(httpx, "stream", _FakeStream(calls=calls))
    mc.start("tiny")
    assert _wait("tiny").state == "done" and calls[0]["Range"] == f"bytes={mc.CHUNK + 10}-"
    assert open(mc.path_of(cat), "rb").read() == DATA


def test_damaged_file_is_deleted(cat, monkeypatch):
    cat["sha256"] = "0" * 64
    monkeypatch.setattr(httpx, "stream", _FakeStream())
    mc.start("tiny")
    j = _wait("tiny")
    assert j.state == "error" and "checksum" in j.error and not os.path.exists(mc.path_of(cat) + ".part")


def test_unknown_ids_and_delete(cat, monkeypatch):
    with pytest.raises(KeyError):
        mc.start("../../etc")
    with pytest.raises(KeyError):
        mc.delete("nope")
    monkeypatch.setattr(httpx, "stream", _FakeStream())
    mc.start("tiny")
    _wait("tiny")
    mc.delete("tiny")
    assert not mc.installed(cat)


def test_fit_by_memory():
    e = {"size": int(4.4e9)}
    assert mc.fit(e, {"ram_gb": 16, "gpu": "G", "vram_gb": 8})[0] == "gpu"
    assert mc.fit(e, {"ram_gb": 16, "gpu": "G", "vram_gb": 4})[0] == "cpu"
    assert mc.fit(e, {"ram_gb": 4, "gpu": "", "vram_gb": 0})[0] == "no"


def test_catalog_endpoints(cat, monkeypatch, tmp_path):
    from fastapi.testclient import TestClient

    import server.app as app_mod
    import server.local_api as local_mod
    from server.config import load_settings
    s = load_settings(str(tmp_path / "data"), bootstrap_policy=None)
    monkeypatch.setattr(httpx, "stream", _FakeStream())
    with TestClient(app_mod.create_app(s)) as c:
        h = {"X-Local-Key": open(os.path.join(s.data_dir, "admin.key"), encoding="utf-8").read().strip()}
        assert c.get("/local/catalog", headers=h).status_code == 404          # not a direct loopback client
        monkeypatch.setattr(local_mod, "is_direct_local", lambda client, headers: True)
        assert c.get("/local/catalog").status_code == 401
        r = c.get("/local/catalog", headers=h).json()
        assert [m["id"] for m in r["models"]] == ["tiny"] and r["system"]["gpu"] == "Test GPU"
        assert c.post("/local/catalog/download", headers=h, json={"id": "other"}).status_code == 404
        assert c.post("/local/catalog/download", headers=h, json={"id": "tiny"}).status_code == 200
        _wait("tiny")
        assert c.get("/local/catalog", headers=h).json()["models"][0]["installed"]
        assert c.post("/local/catalog/download", headers=h, json={"id": "tiny"}).status_code == 409
        assert c.post("/local/catalog/delete", headers=h, json={"id": "tiny"}).json()["ok"]
