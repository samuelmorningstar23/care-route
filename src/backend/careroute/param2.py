"""Param 2 Embedding adapter. The only module that talks to the model.

PARAM2_MODE=api   -> BharatGen embeddings server, POST {base}/v1/embeddings
PARAM2_MODE=local -> open weights bharatgenai/Param2-Embedding-1.4B via Transformers

Never logs input text, never shows the key. No fallback to any other model.
"""
from __future__ import annotations

import threading
import time
from typing import Any

import numpy as np

from . import config

INSTRUCTION = "Retrieve text based on user query."
BATCH_SIZE = 16
RETRIES = 2  # extra attempts after the first, on network errors only
LOCAL_MODEL_ID = "bharatgenai/Param2-Embedding-1.4B"
FULL_DIMENSIONS = 2048

_sleep = time.sleep  # tests replace this so retries run instantly
_state: dict[str, Any] = {"dimensions": None, "last_ok": None, "last_error": None}
_local: dict[str, Any] = {"model": None, "tokenizer": None, "error": None}
_local_lock = threading.Lock()


class Param2Error(Exception):
    """code is "not_configured" | "unreachable" | "bad_response"."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


# ---------------------------------------------------------------- api mode
def build_request(texts: list[str], *, instruction: str | None, cfg: config.Settings) -> tuple[str, dict, dict]:
    """Return (url, headers, json body) for one batch. Easy to change when the event API is known."""
    url = f"{cfg.api_base}/v1/embeddings"
    headers = {"Content-Type": "application/json", "Accept": "application/json"}
    if cfg.api_key:
        headers[cfg.auth_header] = f"{cfg.auth_prefix}{cfg.api_key}"
    body: dict[str, Any] = {"input": list(texts)}
    if instruction:
        body["instruction"] = instruction
    if cfg.model:
        body["model"] = cfg.model
    return url, headers, body


def parse_response(payload: Any, expected: int) -> np.ndarray:
    """Turn the server's JSON into an (n, dim) float32 array, not yet normalised."""
    rows: list[Any]
    if isinstance(payload, dict) and isinstance(payload.get("data"), list):
        items = payload["data"]
        if items and all(isinstance(i, dict) and "index" in i for i in items):
            items = sorted(items, key=lambda i: i["index"])
        rows = [i.get("embedding") if isinstance(i, dict) else i for i in items]
    elif isinstance(payload, dict) and isinstance(payload.get("embeddings"), list):
        rows = payload["embeddings"]
    elif isinstance(payload, list):
        rows = payload
    else:
        raise Param2Error("bad_response", "The model server sent an answer in a shape CareRoute does not understand.")
    if len(rows) != expected:
        raise Param2Error("bad_response", f"The model server returned {len(rows)} vectors for {expected} texts.")
    try:
        arr = np.asarray(rows, dtype=np.float32)
    except (TypeError, ValueError):
        raise Param2Error("bad_response", "The model server sent vectors that are not lists of numbers.") from None
    if arr.ndim != 2 or arr.shape[1] == 0:
        raise Param2Error("bad_response", "The model server sent vectors of uneven or zero length.")
    if not np.all(np.isfinite(arr)):
        raise Param2Error("bad_response", "The model server sent vectors with invalid numbers.")
    return arr


def _api_batch(texts: list[str], instruction: str | None, cfg: config.Settings) -> np.ndarray:
    import httpx

    url, headers, body = build_request(texts, instruction=instruction, cfg=cfg)
    last_exc: Exception | None = None
    for attempt in range(RETRIES + 1):
        try:
            resp = httpx.post(url, headers=headers, json=body, timeout=cfg.timeout)
        except httpx.TransportError as exc:  # network trouble or timeout: retry
            last_exc = exc
            if attempt < RETRIES:
                _sleep(0.5 * (attempt + 1))
                continue
            raise Param2Error(
                "unreachable",
                f"Could not reach the Param 2 model server after {RETRIES + 1} tries ({type(exc).__name__}). "
                "Check the internet connection and BHARATGEN_API_BASE.",
            ) from None
        if resp.status_code in (401, 403):
            raise Param2Error(
                "not_configured",
                f"The model server refused the request (HTTP {resp.status_code}). Check the API key in .env.",
            )
        if resp.status_code >= 500 or resp.status_code == 429:
            if attempt < RETRIES:
                _sleep(0.5 * (attempt + 1))
                continue
            raise Param2Error(
                "unreachable",
                f"The model server is not answering properly right now (HTTP {resp.status_code}). Try again in a minute.",
            )
        if resp.status_code != 200:
            raise Param2Error("bad_response", f"The model server rejected the request (HTTP {resp.status_code}).")
        try:
            payload = resp.json()
        except ValueError:
            raise Param2Error("bad_response", "The model server sent an answer that is not JSON.") from None
        return parse_response(payload, len(texts))
    raise Param2Error("unreachable", f"Could not reach the Param 2 model server ({type(last_exc).__name__}).")


# -------------------------------------------------------------- local mode
def _load_local(cfg: config.Settings):
    with _local_lock:
        if _local["model"] is not None:
            return _local["model"], _local["tokenizer"]
        try:
            import torch  # noqa: F401  (imported only in local mode)
            from transformers import AutoModel, AutoTokenizer
        except ImportError:
            raise Param2Error(
                "not_configured",
                "Local mode needs torch and transformers. Run: .venv/bin/pip install -r requirements-local.txt",
            ) from None
        source = cfg.local_path or LOCAL_MODEL_ID
        kwargs: dict[str, Any] = {"trust_remote_code": True}
        if cfg.hf_token:
            kwargs["token"] = cfg.hf_token
        try:
            tokenizer = AutoTokenizer.from_pretrained(source, **kwargs)
            model = AutoModel.from_pretrained(source, **kwargs)
            model.eval()
        except Exception as exc:  # noqa: BLE001
            raise Param2Error(
                "unreachable",
                f"Could not load the local Param 2 weights ({type(exc).__name__}). "
                "Check PARAM2_LOCAL_PATH or HF_TOKEN and that the model terms were accepted.",
            ) from None
        _local["model"], _local["tokenizer"] = model, tokenizer
        return model, tokenizer


def _local_encode(model, tokenizer, texts: list[str], instruction: str | None) -> np.ndarray:
    """The one place that calls the model's own encode helper. Change here once its signature is known."""
    import torch

    with torch.no_grad():
        if instruction:
            out = model.encode(texts, instruction=instruction)
        else:
            out = model.encode(texts)
    if hasattr(out, "detach"):
        out = out.detach().float().cpu().numpy()
    return np.asarray(out, dtype=np.float32)


def _local_batch(texts: list[str], instruction: str | None, cfg: config.Settings) -> np.ndarray:
    model, tokenizer = _load_local(cfg)
    try:
        arr = _local_encode(model, tokenizer, texts, instruction)
    except Param2Error:
        raise
    except Exception as exc:  # noqa: BLE001
        raise Param2Error("bad_response", f"The local model failed to encode ({type(exc).__name__}).") from None
    if arr.ndim != 2 or arr.shape[0] != len(texts) or not np.all(np.isfinite(arr)):
        raise Param2Error("bad_response", "The local model returned vectors of an unexpected shape.")
    return arr


# ------------------------------------------------------------------ public
def _check_configured(cfg: config.Settings) -> None:
    if cfg.mode == "api":
        if not cfg.api_base or not cfg.api_key:
            raise Param2Error(
                "not_configured",
                "The Param 2 API is not set up. Run scripts/set_key.sh to add the API address and key to .env.",
            )
    elif cfg.mode != "local":
        raise Param2Error("not_configured", "PARAM2_MODE must be api or local.")


def normalise(arr: np.ndarray) -> np.ndarray:
    arr = np.asarray(arr, dtype=np.float32)
    norms = np.linalg.norm(arr, axis=-1, keepdims=True)
    if np.any(norms == 0):
        raise Param2Error("bad_response", "The model returned an all-zero vector.")
    return (arr / norms).astype(np.float32)


def _embed(texts: list[str], instruction: str | None) -> np.ndarray:
    cfg = config.settings()
    try:
        _check_configured(cfg)
        batch_fn = _api_batch if cfg.mode == "api" else _local_batch
        parts = [batch_fn(texts[i : i + BATCH_SIZE], instruction, cfg) for i in range(0, len(texts), BATCH_SIZE)]
        dims = {p.shape[1] for p in parts}
        if len(dims) != 1:
            raise Param2Error("bad_response", "The model returned vectors of different lengths across batches.")
        out = normalise(np.concatenate(parts, axis=0))
    except Param2Error as exc:
        _state["last_error"] = exc.code
        raise
    _state["dimensions"] = int(out.shape[1])
    _state["last_ok"] = time.time()
    _state["last_error"] = None
    return out


def embed_documents(texts: list[str]) -> np.ndarray:
    """float32 (n, dim), rows L2-normalised. Documents carry no instruction."""
    texts = [str(t) for t in texts]
    if not texts:
        return np.zeros((0, _state["dimensions"] or FULL_DIMENSIONS), dtype=np.float32)
    return _embed(texts, None)


def embed_query(text: str) -> np.ndarray:
    """float32 (dim,), L2-normalised. Queries carry the instruction."""
    return _embed([str(text)], INSTRUCTION)[0]


def embed_question(parts: list[str]) -> np.ndarray:
    """float32 (n, dim), L2-normalised. The whole question first, then each of its sentences, in one request."""
    return _embed([str(t) for t in parts], INSTRUCTION)


def describe() -> dict:
    cfg = config.settings()
    if cfg.mode == "local":
        model = cfg.local_path.rsplit("/", 1)[-1] if cfg.local_path else LOCAL_MODEL_ID
    else:
        model = cfg.model or "Param2-Embedding (BharatGen API)"
    return {"model": model, "mode": cfg.mode, "dimensions": _state["dimensions"], "instruction": INSTRUCTION}


def is_configured() -> bool:
    try:
        _check_configured(config.settings())
        return True
    except Param2Error:
        return False


def status() -> dict:
    """What the app knows without calling the model. Never contains the key."""
    return {
        "configured": is_configured(),
        "last_ok": _state["last_ok"],
        "last_error": _state["last_error"],
        "dimensions": _state["dimensions"],
    }


def _reset_for_tests() -> None:
    _state.update({"dimensions": None, "last_ok": None, "last_error": None})


__all__ = [
    "Param2Error",
    "embed_documents",
    "embed_query",
    "embed_question",
    "describe",
    "build_request",
    "parse_response",
    "normalise",
    "status",
    "is_configured",
    "INSTRUCTION",
]
