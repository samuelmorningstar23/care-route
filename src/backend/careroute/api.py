"""HTTP API. Run: uvicorn careroute.api:app --app-dir src/backend --port 8010 --no-access-log"""
from __future__ import annotations

import json
import threading
import time
from collections import defaultdict, deque
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse, JSONResponse, Response
from pydantic import BaseModel, ConfigDict
from starlette.exceptions import HTTPException as StarletteHTTPException

from . import config, param2, search as search_mod
from .records import ALL_INDIA, LANGS, LANGUAGES, RECORD_TYPES, STOP_LABELS, STOPS, district_names, load_needs, load_states, read_json

RATE_LIMIT = 30
RATE_WINDOW = 60.0
STATUS = {
    "bad_query": 422,
    "rate_limited": 429,
    "model_not_configured": 503,
    "model_unavailable": 503,
    "vectors_missing": 503,
    "not_found": 404,
}
TYPE_LABELS = {
    "scheme": {"en": "Scheme", "te": "పథకం", "hi": "योजना"},
    "coverage": {"en": "Insurance cover", "te": "బీమా కవరేజ్", "hi": "बीमा कवर"},
    "cash_support": {"en": "Cash support", "te": "నగదు సాయం", "hi": "नकद सहायता"},
    "service": {"en": "Service", "te": "సేవ", "hi": "सेवा"},
    "facility": {"en": "Hospital or centre", "te": "ఆసుపత్రి లేదా కేంద్రం", "hi": "अस्पताल या केंद्र"},
    "documents": {"en": "Documents", "te": "పత్రాలు", "hi": "दस्तावेज़"},
    "helpline": {"en": "Helpline", "te": "హెల్ప్‌లైన్", "hi": "हेल्पलाइन"},
}

app = FastAPI(title="CareRoute", docs_url=None, redoc_url=None, openapi_url=None)
app.add_middleware(GZipMiddleware, minimum_size=2000)  # records carry many languages

_rate: dict[str, deque] = defaultdict(deque)
_rate_lock = threading.Lock()
_feedback_lock = threading.Lock()


def _error(code: str, message: str, status: int | None = None) -> JSONResponse:
    return JSONResponse({"error": {"code": code, "message": message}}, status_code=status or STATUS.get(code, 400))


@app.exception_handler(RequestValidationError)
async def _validation(request: Request, exc: RequestValidationError):
    errors = exc.errors()
    if any(e.get("type") == "json_invalid" for e in errors):
        return _error("bad_query", "The request is not valid JSON.", 422)
    fields = sorted({".".join(str(x) for x in e.get("loc", [])[1:]) or "body" for e in errors})
    return _error("bad_query", f"Some details in the request are missing or wrong: {', '.join(fields)}.", 422)


@app.exception_handler(StarletteHTTPException)
async def _http(request: Request, exc: StarletteHTTPException):
    if exc.status_code == 404:
        return _error("not_found", "There is nothing at this address.", 404)
    if exc.status_code == 405:
        return _error("bad_query", "This address does not accept that kind of request.", 405)
    return _error("error", "The request could not be handled.", exc.status_code)


@app.exception_handler(Exception)
async def _unexpected(request: Request, exc: Exception):
    # No details: messages could contain request text.
    return _error("server_error", "Something went wrong on the CareRoute server. Try again.", 500)


def _client_key(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def _rate_limited(key: str) -> bool:
    now = time.monotonic()
    with _rate_lock:
        q = _rate[key]
        while q and now - q[0] > RATE_WINDOW:
            q.popleft()
        if len(q) >= RATE_LIMIT:
            return True
        q.append(now)
        return False


def reset_rate_limits() -> None:
    with _rate_lock:
        _rate.clear()


def _state_list() -> list[dict]:
    return [s for s in load_states() if s["id"] != ALL_INDIA]


def _examples() -> list[dict]:
    path = config.data_dir() / "examples.json"
    try:
        data = read_json(path) if path.is_file() else []
    except (OSError, ValueError):
        data = []
    return data if isinstance(data, list) else []


# -------------------------------------------------------------- endpoints
@app.get("/api/health")
def health():
    st = search_mod.store()
    info = param2.describe()
    status = param2.status()
    dims = info["dimensions"] or st.vector_meta.get("dimensions")
    return {
        "ok": True,
        "model": {"model": info["model"], "mode": info["mode"], "dimensions": dims},
        "model_ready": bool(status["configured"] and status["last_error"] is None),
        "vectors_ready": st.vectors_ready,
        "vectors_stale": st.vectors_stale,
        "records": len(st.records),
    }


@app.get("/api/meta")
def meta():
    st = search_mod.store()
    by_state: dict[str, int] = {}
    by_type: dict[str, int] = {}
    sources: set[str] = set()
    checked: list[str] = []
    for r in st.records:
        by_state[r.get("state", "")] = by_state.get(r.get("state", ""), 0) + 1
        by_type[r.get("record_type", "")] = by_type.get(r.get("record_type", ""), 0) + 1
        url = (r.get("source") or {}).get("url")
        if url:
            sources.add(url)
        if r.get("checked_on"):
            checked.append(r["checked_on"])
    return {
        "states": _state_list(),
        "needs": load_needs(),
        "stops": [{"id": s, "label": STOP_LABELS[s]} for s in STOPS],
        "record_types": [{"id": t, "label": TYPE_LABELS[t]} for t in RECORD_TYPES],
        "languages": [{"code": c, "id": c, "name": n, "label": n, "dir": d} for c, n, d in LANGUAGES],
        "examples": _examples(),
        "dataset": {
            "records": len(st.records),
            "sources": len(sources),
            "by_state": by_state,
            "by_type": by_type,
            "checked_on": max(checked) if checked else None,
        },
    }


class SearchBody(BaseModel):
    model_config = ConfigDict(extra="ignore")
    query: str
    lang: str = "en"
    state: str
    district: Optional[str] = None
    stops: Optional[list[str]] = None
    record_types: Optional[list[str]] = None
    need: Optional[str] = None
    top_k: Optional[int] = 5


@app.post("/api/search")
def api_search(body: SearchBody, request: Request):
    if _rate_limited(_client_key(request)):
        return _error("rate_limited", "Too many searches from this device. Wait one minute and try again.")
    if body.lang not in LANGS:
        return _error("bad_query", "That page language is not on the list.")
    if body.state != ALL_INDIA and body.state not in {s["id"] for s in _state_list()}:
        return _error("bad_query", "That state is not on the list. Choose one from the list, or All of India.")
    if body.district and body.district not in district_names(load_states()).get(body.state, set()):
        return _error("bad_query", "That district is not on the list for this state. Choose one from the list or leave it empty.")
    if body.stops and any(s not in STOPS for s in body.stops):
        return _error("bad_query", "Stops must be pay, go, carry or call.")
    if body.record_types and any(t not in RECORD_TYPES for t in body.record_types):
        return _error("bad_query", f"Record types must be among: {', '.join(RECORD_TYPES)}.")
    if body.need and body.need not in {n.get("id") for n in load_needs()}:
        return _error("bad_query", "That need is not on the list.")
    try:
        return search_mod.search(
            body.query,
            state=body.state,
            district=body.district or None,
            stops=body.stops or None,
            record_types=body.record_types or None,
            need=body.need or None,
            top_k=body.top_k or 5,
            allow_recorded=True,
        )
    except search_mod.SearchError as exc:
        return _error(exc.code, exc.message)


def _text_blob(r: dict) -> str:
    parts = [r.get("id", ""), r.get("scheme_name", "")] + list(r.get("service_tags") or [])
    for field in ("title", "summary", "gives", "who", "caveat"):
        parts += list((r.get(field) or {}).values())
    return " ".join(str(p) for p in parts).casefold()


@app.get("/api/records")
def list_records(state: str = "", district: str = "", need: str = "", stop: str = "", type: str = "", q: str = ""):
    out = []
    for r in search_mod.store().records:
        if state and (r.get("state") not in ("IN", state) or state in (r.get("excluded_states") or [])):
            continue
        if district and not search_mod._district_ok(r, district):
            continue
        if need and need not in (r.get("needs") or []):
            continue
        if stop and r.get("stop") != stop:
            continue
        if type and r.get("record_type") != type:
            continue
        if q and q.strip().casefold() not in _text_blob(r):
            continue
        out.append(r)
    return out


@app.get("/api/records/{record_id}")
def get_record(record_id: str):
    st = search_mod.store()
    rec = st.by_id.get(record_id)
    if rec is None:
        return _error("not_found", "No record has that id. It may have been removed when the list was rebuilt.")
    related = [st.by_id[r] for r in rec.get("related_ids") or [] if r in st.by_id]
    return {"record": rec, "related": related}


class FeedbackBody(BaseModel):
    model_config = ConfigDict(extra="ignore")  # question text, if sent, is dropped
    record_id: Optional[str] = None
    query_id: str
    useful: bool
    reason: Optional[str] = None


@app.post("/api/feedback", status_code=204)
def feedback(body: FeedbackBody):
    reason = None
    if body.reason:
        reason, _ = search_mod.remove_personal_details(body.reason[:300])
    line = {
        "time": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "record_id": body.record_id,
        "query_id": body.query_id[:64],
        "useful": "yes" if body.useful else "no",
        "reason": reason,
    }
    path = config.var_dir() / "feedback.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    with _feedback_lock, open(path, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(line, ensure_ascii=False) + "\n")
    return Response(status_code=204)


@app.get("/api/evaluation")
def evaluation():
    path = config.evaluation_results()
    if not path.is_file():
        return _error("not_found", "No evaluation results yet. Run the evaluation scripts first.", 404)
    try:
        return JSONResponse(read_json(path))
    except (OSError, ValueError):
        return _error("not_found", "The evaluation results file could not be read.", 404)


@app.api_route("/api/{rest:path}", methods=["GET", "POST", "PUT", "DELETE", "PATCH"])
def api_unknown(rest: str):
    return _error("not_found", "There is no API endpoint at this address.", 404)


# ------------------------------------------------------------- frontend
@app.get("/{path:path}")
def frontend(path: str):
    dist = config.frontend_dist()
    index = dist / "index.html"
    if path:
        target = (dist / path).resolve()
        try:
            target.relative_to(dist.resolve())
        except ValueError:
            return _error("not_found", "There is nothing at this address.", 404)
        if target.is_file():
            return FileResponse(target)
    if index.is_file():
        return FileResponse(index)
    return JSONResponse(
        {"error": {"code": "frontend_missing", "message": "The web pages are not built yet. Run ./run.sh or build src/frontend."}},
        status_code=404,
    )
