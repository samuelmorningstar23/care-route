"""Search rules. Scores are dot products of Param 2 vectors. Nothing is invented."""
from __future__ import annotations

import json
import re
import threading
import time
import uuid
from collections import OrderedDict
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np

from . import config, documents, param2
from .records import STOPS, load_needs, load_records, read_json, records_path, text_hash, vectors_path, content_text

MAX_QUERY_CHARS = 1000


class SearchError(Exception):
    """code: bad_query | model_not_configured | model_unavailable | vectors_missing"""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


NEED_WEIGHT = 0.7          # chosen on the practice questions only
GENERAL_MARGIN = 0.12
MAIN_NEED_BONUS = 0.05     # records for the main need come before general funds; chosen on the practice questions
MAX_PARTS = 6              # the whole question plus up to this many sentences
TIE_MARGIN = 0.02          # near-ties go to a need of the best scoring record
# Needs that a state's hospital cover can be relevant to. The route then always shows that state's own cover.
HOSPITAL_NEEDS = {"surgery", "heart", "cancer", "kidney", "dialysis", "transplant", "emergency", "eyes", "child",
                  "pregnancy", "blood", "elderly", "hearing"}
SAME_NEED = {"dialysis": {"kidney"}, "kidney": {"dialysis"}}


@dataclass
class Hit:
    id: str
    score: float
    record: dict
    record_sim: float = 0.0
    need_sims: dict | None = None  # the question's need_sim for every need (same dict for all hits)


# ------------------------------------------------------------ personal data
_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
_AADHAAR = re.compile(r"(?<!\d)\d{4}[\s-]?\d{4}[\s-]?\d{4}(?!\d)")
_PHONE = re.compile(r"(?<![\w])(?:\+|00)?(?:91[\s-]?)?0?[6-9]\d(?:[\s-]?\d){8}(?!\d)")
_LANDLINE = re.compile(r"(?<!\d)0\d{2,4}[\s-]\d{6,8}(?!\d)")


def remove_personal_details(text: str) -> tuple[str, bool]:
    """Strip phone numbers, Aadhaar numbers and emails before text reaches the model."""
    out = text
    for pattern in (_EMAIL, _AADHAAR, _PHONE, _LANDLINE):
        out = pattern.sub(" ", out)
    out = re.sub(r"\s+", " ", out).strip()
    return out, out != re.sub(r"\s+", " ", text).strip()


# ------------------------------------------------------------------ script
_SCRIPTS = [
    ("devanagari", 0x0900, 0x097F), ("devanagari", 0xA8E0, 0xA8FF), ("bengali", 0x0980, 0x09FF), ("gurmukhi", 0x0A00, 0x0A7F),
    ("gujarati", 0x0A80, 0x0AFF), ("odia", 0x0B00, 0x0B7F), ("tamil", 0x0B80, 0x0BFF), ("telugu", 0x0C00, 0x0C7F),
    ("kannada", 0x0C80, 0x0CFF), ("malayalam", 0x0D00, 0x0D7F), ("olchiki", 0x1C50, 0x1C7F), ("meetei", 0xABC0, 0xABFF),
    ("meetei", 0xAAE0, 0xAAFF), ("arabic", 0x0600, 0x06FF), ("arabic", 0x0750, 0x077F), ("arabic", 0xFB50, 0xFDFF),
    ("arabic", 0xFE70, 0xFEFF), ("latin", 0x0041, 0x005A), ("latin", 0x0061, 0x007A), ("latin", 0x00C0, 0x024F),
]


def detect_script(text: str) -> str:
    """The script most of the question is written in. Ordinary character ranges, no model."""
    counts: dict[str, int] = {}
    for ch in text:
        cp = ord(ch)
        for name, low, high in _SCRIPTS:
            if low <= cp <= high:
                counts[name] = counts.get(name, 0) + 1
                break
    return max(counts, key=lambda k: counts[k]) if counts else "latin"


def load_threshold(data_dir: Path | None = None) -> dict | None:
    path = (data_dir or config.data_dir()) / "threshold.json"
    if not path.is_file():
        return None
    try:
        data = read_json(path)
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def cutoff_for(query: str, threshold: dict | None) -> float | None:
    if not threshold:
        return None
    by_script = threshold.get("by_script") or {}
    value = by_script.get(detect_script(query), threshold.get("default"))
    return None if value is None else float(value)


# ------------------------------------------------------------------- store
class Store:
    """Records and their vectors, reloaded when the files change on disk."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._sig: tuple | None = None
        self.records: list[dict] = []
        self.by_id: dict[str, dict] = {}
        self.ids: list[str] = []
        self.matrix: np.ndarray | None = None
        self.vectors_ready = False
        self.vectors_stale = False
        self.vector_meta: dict = {}
        self.need_ids: list[str] = []
        self.need_matrix: np.ndarray | None = None

    def _signature(self) -> tuple:
        sig = []
        for path in (records_path(), vectors_path()):
            try:
                st = path.stat()
                sig.append((str(path), st.st_mtime_ns, st.st_size))
            except OSError:
                sig.append((str(path), None, None))
        return tuple(sig)

    def refresh(self) -> "Store":
        sig = self._signature()
        with self._lock:
            if sig == self._sig:
                return self
            self._sig = sig
            self.records = load_records()
            self.by_id = {r["id"]: r for r in self.records if isinstance(r, dict) and "id" in r}
            self.ids, self.matrix, self.vectors_ready, self.vectors_stale, self.vector_meta = [], None, False, False, {}
            self.need_ids, self.need_matrix = [], None
            vp = vectors_path()
            if not vp.is_file() or not self.records:
                return self
            try:
                with np.load(vp, allow_pickle=False) as npz:
                    ids = [str(x) for x in npz["ids"]]
                    vectors = np.asarray(npz["vectors"], dtype=np.float32)
                    hashes = [str(x) for x in npz["hashes"]] if "hashes" in npz else []
                    meta = json.loads(str(npz["model"])) if "model" in npz else {}
                    created = str(npz["created_at"]) if "created_at" in npz else None
                    need_ids = [str(x) for x in npz["need_ids"]] if "need_ids" in npz else []
                    need_vectors = np.asarray(npz["need_vectors"], dtype=np.float32) if "need_vectors" in npz else None
                    need_hashes = [str(x) for x in npz["need_hashes"]] if "need_hashes" in npz else []
            except (OSError, ValueError, KeyError):
                return self
            keep_ids, rows = [], []
            stale = len(hashes) != len(ids)
            for i, rid in enumerate(ids):
                rec = self.by_id.get(rid)
                if rec is None:
                    stale = True
                    continue
                if i < len(hashes) and hashes[i] != text_hash(content_text(rec)):
                    stale = True
                keep_ids.append(rid)
                rows.append(i)
            if set(self.by_id) - set(keep_ids):
                stale = True
            # Need vectors: describe[0] of every need except "any".
            want = {n["id"]: text_hash(n["describe"][0]) for n in load_needs()
                    if n.get("id") != "any" and n.get("describe")}
            if need_vectors is not None and need_ids and need_vectors.ndim == 2 and len(need_ids) == need_vectors.shape[0]:
                self.need_ids, self.need_matrix = need_ids, need_vectors
                have = dict(zip(need_ids, need_hashes)) if len(need_hashes) == len(need_ids) else {}
                if set(want) != set(need_ids) or any(have.get(k) != v for k, v in want.items()):
                    stale = True
            else:
                stale = True
            self.ids = keep_ids
            self.matrix = vectors[rows] if rows else None
            self.vectors_ready = self.matrix is not None and self.need_matrix is not None
            self.vectors_stale = stale
            self.vector_meta = {"model": meta, "created_at": created, "dimensions": int(vectors.shape[1]) if vectors.ndim == 2 else None}
            return self


STORE = Store()


def store() -> Store:
    return STORE.refresh()


# ------------------------------------------------------------ words of crisis
# Plain word matching. Anyone who writes about ending their life sees the mental health helpline first,
# whatever the scores say.
_CRISIS = re.compile(
    r"suicid|kill (?:my|him|her)self|end (?:my|his|her) life|want(?:s)? to die|don'?t want to live|self.?harm|khud ?kushi|atma ?hatya|marna cha(?:h|ah)|jeena nahi|chachipo|chanipo(?:ta|va)"
    r"|आत्महत्या|आत्मघात|ख़?ुदकुशी|मरना चाह|मर जाना चाह|जीना नहीं|जान दे|ఆత్మహత్య|చనిపోవాల|చనిపోత|చచ్చిపోవాల|బతకాలని లేదు|தற்கொலை|சாக வேண்டும்|செத்துப்|உயிரை மாய்"
    r"|আত্মহত্যা|মরে যেতে|মরতে চা|বাঁচতে চাই না|ಆತ್ಮಹತ್ಯೆ|ಸಾಯಬೇಕು|ആത്മഹത്യ|മരിക്കണം|આત્મહત્યા|મરી જવું|ਖ਼?ੁਦਕੁਸ਼ੀ|ਮਰਨਾ ਚਾਹ|ଆତ୍ମହତ୍ୟା|ମରିବାକୁ|خود ?کشی|مرنا چاہ", re.I)


# --------------------------------------------------------- long questions
_SENTENCE_END = re.compile(r"(?<=[.?!\u0964])\s+|\n+")


def question_parts(text: str) -> list[str]:
    """The whole question, then each sentence when there is more than one.

    In a long question the sentence that names the illness gets drowned out by the ones about money and
    travel. Each sentence is compared with the needs on its own, and the closest one counts.
    """
    parts = [p.strip() for p in _SENTENCE_END.split(text) if len(p.strip()) > 8]
    return [text] + (parts[:MAX_PARTS] if len(parts) > 1 else [])


# ----------------------------------------------------------------- ranking
def _district_ok(rec: dict, district: str | None) -> bool:
    if not district:
        return True
    d = rec.get("districts") or ["all"]
    return d == ["all"] or "all" in d or district in d


def need_sims_for(qvec, st: "Store | None" = None) -> dict[str, float]:
    """need_sim: dot product of the question with each need's description vector.

    qvec may be one vector, or several rows (the whole question and its sentences); the closest row counts.
    """
    st = st or store()
    if st.need_matrix is None or not st.need_ids:
        return {}
    q = np.atleast_2d(np.asarray(qvec, dtype=np.float32))
    return {nid: float(v) for nid, v in zip(st.need_ids, (st.need_matrix @ q.T).max(axis=1))}


def _record_need_score(needs: list[str], sims: dict[str, float], median: float) -> float:
    vals = [sims[n] for n in needs if n in sims]
    if vals:
        return max(vals)
    return median  # only "any" (or no known need): the median need_sim


def rank_records(qvec, *, state, district=None, stops=None, record_types=None, need=None) -> list[Hit]:
    """score = (record_sim + 0.7 * n) / 1.7, n = highest need_sim among the record's needs."""
    st = store()
    if st.matrix is None:
        return []
    rows = np.atleast_2d(np.asarray(qvec, dtype=np.float32))
    record_sims = st.matrix @ rows[0]  # records are compared with the whole question
    sims = need_sims_for(rows, st)
    median = float(np.median(list(sims.values()))) if sims else 0.0
    hits = []
    for rid, rsim in zip(st.ids, record_sims):
        rec = st.by_id[rid]
        if rec.get("state") not in ("IN", state) or state in (rec.get("excluded_states") or []):
            continue
        if not _district_ok(rec, district):
            continue
        if stops and rec.get("stop") not in stops:
            continue
        if record_types and rec.get("record_type") not in record_types:
            continue
        needs = rec.get("needs") or []
        if need and need not in needs and "any" not in needs:
            continue
        if sims:
            score = (float(rsim) + NEED_WEIGHT * _record_need_score(needs, sims, median)) / (1.0 + NEED_WEIGHT)
        else:
            score = float(rsim)  # need vectors missing; search() refuses to run in that case
        hits.append(Hit(rid, score, rec, float(rsim), sims))
    hits.sort(key=lambda h: (-h.score, h.id))
    if hits and sims:  # then lift the records tagged with the main need
        main = main_need(sims, forced=need, top_needs=hits[0].record.get("needs") or [])
        for h in hits:
            if main in (h.record.get("needs") or []):
                h.score += MAIN_NEED_BONUS
        hits.sort(key=lambda h: (-h.score, h.id))
    return hits


def main_need(need_sims: dict[str, float], forced: str | None = None, top_needs: list[str] | None = None) -> str | None:
    """The need with the highest need_sim. A general need gives way to a specific one within 0.12.

    if a need of the best scoring record is within 0.02 of the winner, it wins
    (live example: "My mother needs dialysis..." gave blood 0.546 vs dialysis 0.543).
    """
    if forced:
        return forced
    sims = {k: v for k, v in (need_sims or {}).items() if k != "any"}
    if not sims:
        return None
    general = {n["id"] for n in load_needs() if n.get("general")}
    best = max(sims, key=lambda k: (sims[k], k))
    if best in general:
        close = [k for k in sims if k not in general and sims[best] - sims[k] <= GENERAL_MARGIN]
        if close:
            best = max(close, key=lambda k: (sims[k], k))
    if top_needs and best not in top_needs:
        near = [k for k in top_needs if k in sims and abs(sims[best] - sims[k]) <= TIE_MARGIN
                and (k not in general or best in general)]  # never undo the spec
        if near:
            best = max(near, key=lambda k: (sims[k], k))
    return best


def _entry(hit: Hit, via: str, linked_from: str | None) -> dict:
    return {"id": hit.id, "score": round(hit.score, 4), "via": via, "linked_from": linked_from, "record": hit.record}


def build_route(hits, cutoff, need: str | None = None) -> dict:
    """{"need": id|None, "route": [{"stop","records"}]} with the four stops in order.

    The cutoff decides whether there is a match at all. Then need tags decide which records belong
    and the score decides their order. Never fills a stop with something unrelated.
    """
    hits = list(hits)
    if need is None:
        need = main_need(hits[0].need_sims if hits else {})
    route = {s: [] for s in STOPS}
    if cutoff is not None and (not hits or hits[0].score < cutoff):
        return {"need": None, "route": [{"stop": s, "records": []} for s in STOPS]}
    if not need:
        return {"need": None, "route": [{"stop": s, "records": route[s]} for s in STOPS]}
    used: set[str] = set()
    same = SAME_NEED.get(need, set())
    exact = [h for h in hits if need in (h.record.get("needs") or [])]
    sibling = [h for h in hits if need not in (h.record.get("needs") or [])
               and same & set(h.record.get("needs") or [])]
    for h in exact + sibling:  # exact matches first, each group in score order
        stop = h.record.get("stop")
        if stop in route and len(route[stop]) < 2:
            route[stop].append(_entry(h, "match", None))
            used.add(h.id)
    # Within a stop, a record that says exactly what it gives (an amount, a free service) comes first.
    for stop in route:
        route[stop].sort(key=lambda e: not str((e["record"].get("gives") or {}).get("en") or "").strip())
    # The chosen state's own hospital cover belongs in "who can pay" for anything treated in a hospital.
    own = next((h for h in hits if h.record.get("state") != "IN" and h.record.get("stop") == "pay"
                and h.record.get("record_type") == "coverage" and "any" in (h.record.get("needs") or [])), None)
    if own and need in HOSPITAL_NEEDS and not any(e["record"].get("state") != "IN" for e in route["pay"]):
        route["pay"] = [_entry(own, "linked", None)] + route["pay"][:1]
        used = {e["id"] for entries in route.values() for e in entries}
    # Empty stops: related_ids of the matched records. Linked records must have passed the same filters.
    by_id = {h.id: h for h in hits}
    sources = [e for s in STOPS for e in route[s]]
    for src in sources:
        for rel in src["record"].get("related_ids") or []:
            h = by_id.get(rel)
            if h is None or h.id in used:
                continue
            stop = h.record.get("stop")
            if stop in route and not any(e["via"] == "match" for e in route[stop]) and len(route[stop]) < 2:
                route[stop].append(_entry(h, "linked", src["id"]))
                used.add(h.id)
    # A linked cover record may still bring its own documents and helpline.
    for src in [e for s in ("pay", "go") for e in route[s] if e["via"] == "linked"]:
        for rel in src["record"].get("related_ids") or []:
            h = by_id.get(rel)
            stop = h.record.get("stop") if h else None
            if h and h.id not in used and stop in ("carry", "call") and len(route[stop]) < 1:
                route[stop].append(_entry(h, "linked", src["id"]))
                used.add(h.id)
    # Still no papers: show the paper lists that schemes already in the route give themselves.
    if not route["carry"]:
        named = [e for s in ("pay", "go") for e in route[s] if (e["record"].get("carry") or {}).get("en")]
        route["carry"] = [{**e, "via": "linked", "linked_from": None} for e in named[:2]]
    if not route["call"]:
        for h in hits:  # hits are in score order
            if h.record.get("stop") == "call" and "any" in (h.record.get("needs") or []) and h.id not in used:
                route["call"].append(_entry(h, "linked", None))
                break
    return {"need": need, "route": [{"stop": s, "records": route[s]} for s in STOPS]}


# ---------------------------------------------------------- recorded mode
def _norm_q(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip().casefold()


def recorded_response(query: str, state: str) -> dict | None:
    path = config.data_dir() / "recorded_examples.json"
    if not path.is_file():
        return None
    try:
        data = read_json(path)
    except (OSError, ValueError):
        return None
    for ex in data.get("examples", []) if isinstance(data, dict) else []:
        if _norm_q(ex.get("text", "")) == _norm_q(query) and ex.get("state") == state and ex.get("response"):
            resp = json.loads(json.dumps(ex["response"]))
            resp["query_id"] = uuid.uuid4().hex
            resp["mode"] = "recorded"
            resp["recorded_at"] = ex.get("recorded_at") or data.get("recorded_at")
            return resp
    return None


# ------------------------------------------------------------------ search
_recent: "OrderedDict[tuple[str, ...], np.ndarray]" = OrderedDict()
_recent_lock = threading.Lock()


def _question_vectors(parts: list[str]) -> np.ndarray:
    """Ask Param 2, or reuse its answer to the same question from the last few hundred. Memory only, never disk."""
    key = tuple(parts)
    with _recent_lock:
        if key in _recent:
            _recent.move_to_end(key)
            return _recent[key]
    vectors = param2.embed_question(parts)
    with _recent_lock:
        _recent[key] = vectors
        while len(_recent) > 300:
            _recent.popitem(last=False)
    return vectors


def _need_obj(need_id: str | None) -> dict | None:
    if not need_id:
        return None
    for n in load_needs():
        if n.get("id") == need_id:
            return {"id": need_id, "label": n.get("label") or {}}
    return {"id": need_id, "label": {"en": need_id}}


def search(query, *, state, district=None, stops=None, record_types=None, need=None, top_k=5, allow_recorded=False) -> dict:
    """The one search used by the app, the evaluation and record_examples.py.

    allow_recorded is only set by the web API: when the live model cannot be reached and the
    exact example question was saved by scripts/record_examples.py, that saved real response is returned
    with mode "recorded".
    """
    if not isinstance(query, str) or not query.strip():
        raise SearchError("bad_query", "Type a few words about the health need first.")
    if len(query) > MAX_QUERY_CHARS:
        raise SearchError("bad_query", f"The question is too long. Keep it under {MAX_QUERY_CHARS} characters.")
    if not state:
        raise SearchError("bad_query", "Choose a state first.")
    top_k = max(1, min(int(top_k or 5), 20))
    cleaned, removed = remove_personal_details(query)
    if not cleaned:
        raise SearchError("bad_query", "Only personal details were typed. Describe the health need instead.")

    st = store()
    no_filters = not (district or stops or record_types or need)
    index_missing = None
    if not st.records or st.matrix is None:
        index_missing = "The search index is not built yet. Run scripts/build_records.py and then scripts/build_vectors.py."
    elif st.need_matrix is None:
        index_missing = "The need vectors are missing. Run scripts/build_vectors.py again."
    if index_missing and not allow_recorded:
        raise SearchError("vectors_missing", index_missing)  # checked before the model, so no call is wasted

    t0 = time.perf_counter()
    try:
        qvec = _question_vectors(question_parts(cleaned))
    except param2.Param2Error as exc:
        if allow_recorded and no_filters:
            saved = recorded_response(query, state)
            if saved is not None:
                saved["removed_personal_details"] = removed
                return saved
        if exc.code == "not_configured":
            raise SearchError("model_not_configured", exc.message) from None
        raise SearchError("model_unavailable", exc.message) from None
    t1 = time.perf_counter()
    if index_missing:
        raise SearchError("vectors_missing", index_missing)

    if st.matrix.shape[1] != qvec.shape[-1] or st.need_matrix.shape[1] != qvec.shape[-1]:
        raise SearchError(
            "vectors_missing",
            "The saved vectors were made with a different model size. Run scripts/build_vectors.py again.",
        )

    crisis = bool(_CRISIS.search(cleaned))
    if crisis:
        need = "mental"
    hits = rank_records(qvec, state=state, district=district, stops=stops, record_types=record_types, need=need)
    if crisis:  # only the records about mental health, whatever they score
        hits = [h for h in hits if "mental" in (h.record.get("needs") or [])] or hits
    cutoff = None if crisis else cutoff_for(cleaned, load_threshold())
    best = hits[0].score if hits else None
    resp: dict[str, Any] = {
        "query_id": uuid.uuid4().hex,
        "mode": "live",
        "recorded_at": None,
        "match": "found",
        "need": None,
        "route": [{"stop": s, "records": []} for s in STOPS],
        "results": [],
        "nearest": [],
        "passages": [],
        "cutoff": cutoff,
        "removed_personal_details": removed,
        "timing_ms": {"model": 0, "rank": 0},
    }
    if best is None or (cutoff is not None and best < cutoff):
        resp["match"] = "none"
        resp["nearest"] = [
            {"rank": i + 1, "id": h.id, "score": round(h.score, 4), "record": h.record} for i, h in enumerate(hits[:3])
        ]
    else:
        top_needs = [n for n in (hits[0].record.get("needs") or []) if n != "any"]
        built = build_route(hits, cutoff, need=main_need(need_sims_for(qvec, st), forced=need, top_needs=top_needs))
        resp["need"] = _need_obj(built["need"])
        resp["route"] = built["route"]
        above = [h for h in hits if cutoff is None or h.score >= cutoff]
        resp["results"] = [
            {"rank": i + 1, "id": h.id, "score": round(h.score, 4), "record": h.record} for i, h in enumerate(above[:top_k])
        ]
    # Passages from official documents, in the documents' own words. Same question vectors, no second model call.
    doc_cutoff = (load_threshold() or {}).get("documents")
    resp["passages"] = [] if crisis else documents.find(qvec, state=state, cutoff=doc_cutoff)
    t2 = time.perf_counter()
    resp["timing_ms"] = {"model": int(round((t1 - t0) * 1000)), "rank": int(round((t2 - t1) * 1000))}
    return resp
