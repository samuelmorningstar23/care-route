"""Param 2 adapter: request building, response parsing, retries, error codes. No network is used."""
import httpx
import numpy as np
import pytest
from conftest import FIXTURE_KEY

from careroute import config, param2


class FakePost:
    """Stands in for httpx.post. Each item in `script` is an exception to raise or (status, json|text)."""

    def __init__(self, script):
        self.script = list(script)
        self.calls = []

    def __call__(self, url, headers=None, json=None, timeout=None):
        self.calls.append({"url": url, "headers": headers, "json": json, "timeout": timeout})
        item = self.script.pop(0)
        if isinstance(item, Exception):
            raise item
        status, payload = item
        req = httpx.Request("POST", url)
        if isinstance(payload, str):
            return httpx.Response(status, text=payload, request=req)
        return httpx.Response(status, json=payload, request=req)


def ok_payload(n, dim=4):
    return {"data": [{"index": i, "embedding": [float(i + 1), 1.0, 0.0, 0.0][:dim]} for i in range(n)]}


def test_build_request_query_has_instruction_and_auth():
    cfg = config.settings()
    url, headers, body = param2.build_request(["hello"], instruction=param2.INSTRUCTION, cfg=cfg)
    assert url == "https://param2.fixture.invalid/v1/embeddings"
    assert headers["Authorization"] == f"Bearer {FIXTURE_KEY}"
    assert body == {"input": ["hello"], "instruction": "Retrieve text based on user query."}


def test_build_request_documents_no_instruction_model_only_when_set(monkeypatch):
    url, headers, body = param2.build_request(["a", "b"], instruction=None, cfg=config.settings())
    assert body == {"input": ["a", "b"]}
    monkeypatch.setenv("PARAM2_MODEL", "param2-embed")
    monkeypatch.setenv("BHARATGEN_AUTH_HEADER", "X-API-Key")
    monkeypatch.setenv("BHARATGEN_AUTH_PREFIX", "")
    url, headers, body = param2.build_request(["a"], instruction=None, cfg=config.settings())
    assert body["model"] == "param2-embed"
    assert headers["X-API-Key"] == FIXTURE_KEY


def test_parse_response_shapes_and_order():
    arr = param2.parse_response({"data": [{"index": 1, "embedding": [0, 2]}, {"index": 0, "embedding": [3, 0]}]}, 2)
    assert arr.tolist() == [[3, 0], [0, 2]]
    assert param2.parse_response({"embeddings": [[1, 2]]}, 1).shape == (1, 2)
    assert param2.parse_response([[1, 2]], 1).shape == (1, 2)


@pytest.mark.parametrize(
    "payload,n",
    [({"nope": 1}, 1), ({"data": []}, 1), ({"data": [{"embedding": ["x"]}]}, 1), ([[1, 2], [1]], 2), ([[float("nan"), 1.0]], 1)],
)
def test_parse_response_bad(payload, n):
    with pytest.raises(param2.Param2Error) as e:
        param2.parse_response(payload, n)
    assert e.value.code == "bad_response"


def test_embed_query_normalised_float32(monkeypatch):
    fake = FakePost([(200, {"data": [{"index": 0, "embedding": [3.0, 4.0]}]})])
    monkeypatch.setattr(httpx, "post", fake)
    v = param2.embed_query("dialysis")
    assert v.dtype == np.float32 and v.shape == (2,)
    assert np.allclose(v, [0.6, 0.8])
    assert fake.calls[0]["json"]["instruction"] == param2.INSTRUCTION


def test_embed_documents_batches_of_16(monkeypatch):
    fake = FakePost([(200, ok_payload(16)), (200, ok_payload(4))])
    monkeypatch.setattr(httpx, "post", fake)
    out = param2.embed_documents([f"t{i}" for i in range(20)])
    assert out.shape == (20, 4)
    assert [len(c["json"]["input"]) for c in fake.calls] == [16, 4]
    assert all("instruction" not in c["json"] for c in fake.calls)
    assert np.allclose(np.linalg.norm(out, axis=1), 1.0, atol=1e-5)


def test_two_retries_then_success(monkeypatch):
    fake = FakePost([httpx.ConnectError("x"), httpx.ReadTimeout("x"), (200, ok_payload(1))])
    monkeypatch.setattr(httpx, "post", fake)
    assert param2.embed_query("q").shape == (4,)
    assert len(fake.calls) == 3


def test_unreachable_after_retries(monkeypatch):
    fake = FakePost([httpx.ConnectError("x")] * 3)
    monkeypatch.setattr(httpx, "post", fake)
    with pytest.raises(param2.Param2Error) as e:
        param2.embed_query("q")
    assert e.value.code == "unreachable" and len(fake.calls) == 3


def test_server_error_retried_then_unreachable(monkeypatch):
    monkeypatch.setattr(httpx, "post", FakePost([(503, {"e": 1})] * 3))
    with pytest.raises(param2.Param2Error) as e:
        param2.embed_query("q")
    assert e.value.code == "unreachable"


@pytest.mark.parametrize("status,code", [(401, "not_configured"), (403, "not_configured"), (400, "bad_response"), (422, "bad_response")])
def test_http_error_codes(monkeypatch, status, code):
    monkeypatch.setattr(httpx, "post", FakePost([(status, {"error": FIXTURE_KEY})]))
    with pytest.raises(param2.Param2Error) as e:
        param2.embed_query("q")
    assert e.value.code == code
    assert FIXTURE_KEY not in str(e.value)


def test_not_json_is_bad_response(monkeypatch):
    monkeypatch.setattr(httpx, "post", FakePost([(200, "<html>oops</html>")]))
    with pytest.raises(param2.Param2Error) as e:
        param2.embed_query("q")
    assert e.value.code == "bad_response"


@pytest.mark.parametrize("missing", ["BHARATGEN_API_BASE", "BHARATGEN_API_KEY"])
def test_not_configured(monkeypatch, missing):
    monkeypatch.setenv(missing, "")
    with pytest.raises(param2.Param2Error) as e:
        param2.embed_query("q")
    assert e.value.code == "not_configured"


def test_describe_never_has_key():
    d = param2.describe()
    assert set(d) == {"model", "mode", "dimensions", "instruction"}
    assert FIXTURE_KEY not in repr(d)
    assert FIXTURE_KEY not in repr(config.settings()) and FIXTURE_KEY not in str(config.settings())


def test_local_mode_without_packages_is_clear(monkeypatch):
    import builtins

    real_import = builtins.__import__

    def no_torch(name, *a, **k):
        if name in ("torch", "transformers"):
            raise ImportError(name)
        return real_import(name, *a, **k)

    monkeypatch.setenv("PARAM2_MODE", "local")
    monkeypatch.setattr(builtins, "__import__", no_torch)
    monkeypatch.setitem(param2._local, "model", None)
    with pytest.raises(param2.Param2Error) as e:
        param2.embed_query("q")
    assert e.value.code == "not_configured" and "requirements-local.txt" in e.value.message
