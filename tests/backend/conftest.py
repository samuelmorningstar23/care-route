"""Backend test setup.

FIXTURE ONLY: the vectors here are hand-made test fixtures, not Param 2 output.
They replace param2.embed_query / embed_documents inside tests only, so the search rules
can be checked without the model. Nothing in src/, scripts/ or data/ uses them.
"""
from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src" / "backend"))

from careroute import param2, search  # noqa: E402
from careroute.records import content_text, text_hash  # noqa: E402

FIXTURES = Path(__file__).parent / "fixtures"
FIXTURE_KEY = "sk-FIXTURE-not-a-real-key-7731"

# Axes of the fixture vector space: dialysis, heart, documents, helpline, pregnancy, unrelated
FIXTURE_RECORD_VECTORS = {
    "fx-dialysis-pay": [1.0, 0.0, 0.0, 0.0, 0.0, 0.0],
    "fx-dialysis-go": [0.9, 0.0, 0.0, 0.0, 0.0, 0.1],
    "fx-dialysis-go-guntur": [0.95, 0.0, 0.0, 0.0, 0.0, 0.0],
    "fx-dialysis-docs": [0.2, 0.0, 1.0, 0.0, 0.0, 0.0],
    "fx-kidney-helpline": [0.2, 0.0, 0.0, 1.0, 0.0, 0.0],
    "fx-heart-pay": [0.0, 1.0, 0.0, 0.0, 0.0, 0.0],
    "fx-any-helpline": [0.3, 0.3, 0.0, 0.8, 0.0, 0.0],
    "fx-other-state": [1.0, 0.0, 0.0, 0.0, 0.0, 0.0],
}
# FIXTURE need vectors (same 6 axes). Needs not listed sit on the "unrelated" axis with a small spread.
FIXTURE_NEED_VECTORS = {
    "dialysis": [1.0, 0.0, 0.0, 0.0, 0.0, 0.0],
    "kidney": [0.9, 0.0, 0.0, 0.0, 0.0, 0.3],
    "heart": [0.0, 1.0, 0.0, 0.0, 0.0, 0.0],
    "pregnancy": [0.0, 0.0, 0.0, 0.0, 1.0, 0.0],
    "surgery": [0.6, 0.6, 0.0, 0.0, 0.0, 0.2],  # general: close to both dialysis and heart
}
FIXTURE_QUERY_WORDS = [
    (0, ("dialysis", "డయాలసిస్", "डायलिसिस")),
    (1, ("heart", "గుండె", "दिल")),
    (4, ("pregnan", "delivery")),
]


def _unit(v) -> np.ndarray:
    a = np.asarray(v, dtype=np.float32)
    return a / np.linalg.norm(a)


def fixture_embed_query(text: str) -> np.ndarray:
    """FIXTURE: keyword-based stand-in for Param 2, used only inside tests."""
    v = [0.0] * 6
    for axis, words in FIXTURE_QUERY_WORDS:
        if any(w in text.lower() for w in words):
            v[axis] = 1.0
    if not any(v):
        v[5] = 1.0
    return _unit(v)


def fixture_embed_documents(texts: list[str]) -> np.ndarray:
    """FIXTURE: never used to make data/vectors.npz. Tests build vectors from FIXTURE_RECORD_VECTORS."""
    return np.stack([fixture_embed_query(t) for t in texts]) if texts else np.zeros((0, 6), dtype=np.float32)


def fixture_need_vectors(data_dir: Path):
    needs = [n for n in json.loads((data_dir / "needs.json").read_text(encoding="utf-8")) if n["id"] != "any"]
    ids = [n["id"] for n in needs]
    vecs = np.stack([_unit(FIXTURE_NEED_VECTORS.get(i, [0.05, 0.05, 0.1, 0.1, 0.05, 1.0])) for i in ids])
    return ids, vecs, [text_hash(n["describe"][0]) for n in needs]


def write_fixture_vectors(data_dir: Path, records: list[dict], with_needs: bool = True) -> None:
    ids = [r["id"] for r in records]
    vectors = np.stack([_unit(FIXTURE_RECORD_VECTORS.get(i, [0.9, 0.1, 0.0, 0.0, 0.0, 0.1])) for i in ids])
    extra = {}
    if with_needs:
        nids, nvecs, nhashes = fixture_need_vectors(data_dir)
        extra = {"need_ids": np.array(nids, dtype=str), "need_vectors": nvecs.astype(np.float32),
                 "need_hashes": np.array(nhashes, dtype=str)}
    np.savez(
        data_dir / "vectors.npz",
        ids=np.array(ids, dtype=str),
        vectors=vectors,
        hashes=np.array([text_hash(content_text(r)) for r in records], dtype=str),
        model=np.array(json.dumps({"model": "FIXTURE vectors for tests", "mode": "fixture"})),
        created_at=np.array("2026-12-17T00:00:00+00:00"),
        **extra,
    )


@pytest.fixture
def data_dir(tmp_path, monkeypatch):
    """A temporary data folder with fixture records and fixture vectors."""
    d = tmp_path / "data"
    d.mkdir()
    shutil.copy(ROOT / "data" / "needs.json", d / "needs.json")
    shutil.copy(FIXTURES / "states.json", d / "states.json")
    shutil.copy(ROOT / "data" / "examples.json", d / "examples.json")
    # needs.json must exist before the fixture need vectors are written
    records = json.loads((FIXTURES / "records.json").read_text(encoding="utf-8"))
    for r in records:
        r["content_text"] = content_text(r)
        r["language"] = "en"
    (d / "records.json").write_text(json.dumps(records, ensure_ascii=False), encoding="utf-8")
    write_fixture_vectors(d, records)
    monkeypatch.setenv("CAREROUTE_DATA_DIR", str(d))
    monkeypatch.setenv("CAREROUTE_VAR_DIR", str(tmp_path / "var"))
    monkeypatch.setenv("CAREROUTE_EVAL_RESULTS", str(tmp_path / "results.json"))
    monkeypatch.setenv("CAREROUTE_FRONTEND_DIST", str(tmp_path / "dist"))
    search.STORE._sig = None
    return d


@pytest.fixture(autouse=True)
def isolated_env(monkeypatch, tmp_path):
    """Never read the real .env in tests. Use a fixture key that must never appear in output."""
    monkeypatch.setenv("CAREROUTE_ENV_FILE", str(tmp_path / "no-such.env"))
    monkeypatch.setenv("PARAM2_MODE", "api")
    monkeypatch.setenv("BHARATGEN_API_BASE", "https://param2.fixture.invalid")
    monkeypatch.setenv("BHARATGEN_API_KEY", FIXTURE_KEY)
    monkeypatch.setenv("PARAM2_MODEL", "")
    monkeypatch.delenv("BHARATGEN_AUTH_HEADER", raising=False)
    monkeypatch.delenv("BHARATGEN_AUTH_PREFIX", raising=False)
    monkeypatch.setattr(param2, "_sleep", lambda s: None)
    param2._reset_for_tests()
    search._recent.clear()
    from careroute import api

    api.reset_rate_limits()
    yield


@pytest.fixture
def fixture_model(monkeypatch):
    """Replace the two embed functions with FIXTURE ones (tests only)."""
    monkeypatch.setattr(param2, "embed_query", fixture_embed_query)
    monkeypatch.setattr(param2, "embed_question", lambda parts: np.stack([param2.embed_query(p) for p in parts]))
    monkeypatch.setattr(param2, "embed_documents", fixture_embed_documents)
    return fixture_embed_query
