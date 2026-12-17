"""Find passages in official documents. The words shown are the document's own: nothing is written or changed."""
from __future__ import annotations

import threading

import numpy as np

from . import config
from .records import read_json

_lock = threading.Lock()
_cache: dict = {"sig": None, "passages": [], "matrix": None, "opened_on": None}


def _load() -> dict:
    data = config.data_dir()
    text, vec = data / "documents" / "passages.json", data / "doc_vectors.npz"
    if not text.is_file() or not vec.is_file():
        return {"passages": [], "matrix": None, "opened_on": None}
    sig = (str(text), text.stat().st_mtime_ns, vec.stat().st_mtime_ns)
    with _lock:
        if _cache["sig"] != sig:
            body = read_json(text)
            with np.load(vec) as z:
                ids, matrix = [str(i) for i in z["ids"]], z["vectors"].astype(np.float32)
            rows = body.get("passages") or []
            if [p["id"] for p in rows] != ids:
                return {"passages": [], "matrix": None, "opened_on": None}
            _cache.update(sig=sig, passages=rows, matrix=matrix, opened_on=body.get("opened_on"))
        return dict(_cache)


def find(question_rows: np.ndarray, *, state: str, cutoff: float | None, limit: int = 3) -> list[dict]:
    """Closest passages, using the vectors already made for the question. No extra model call."""
    store = _load()
    rows = np.atleast_2d(np.asarray(question_rows, dtype=np.float32))
    if store["matrix"] is None or store["matrix"].shape[1] != rows.shape[1]:
        return []
    scores = store["matrix"] @ rows[0]  # the whole question
    out, per_page = [], {}
    for i in np.argsort(-scores):
        p, score = store["passages"][i], float(scores[i])
        if cutoff is not None and score < cutoff:
            break
        if p.get("state") not in (None, "IN", state) or per_page.get(p["url"], 0) >= 1:
            continue
        per_page[p["url"]] = per_page.get(p["url"], 0) + 1
        out.append({"id": p["id"], "text": p["text"], "title": p["title"], "publisher": p["publisher"], "url": p["url"],
                    "kind": p["kind"], "score": round(score, 4), "opened_on": store["opened_on"]})
        if len(out) >= limit:
            break
    return out
