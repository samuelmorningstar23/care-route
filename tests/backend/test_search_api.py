"""Search rules and HTTP API, using FIXTURE vectors (see conftest.py)."""
import json
import subprocess
import sys

import httpx
import numpy as np
import pytest
from conftest import FIXTURE_KEY, ROOT, fixture_embed_query
from fastapi.testclient import TestClient

from careroute import api, param2, search
from careroute.records import STOPS

DIALYSIS_Q = "My mother needs dialysis in Andhra Pradesh"


@pytest.fixture
def client(data_dir):
    return TestClient(api.app)


# ---------------------------------------------------------------- search
def test_ranking_order_and_state_filter(data_dir):
    hits = search.rank_records(fixture_embed_query(DIALYSIS_Q), state="AP")
    scores = [h.score for h in hits]
    assert scores == sorted(scores, reverse=True)
    ids = [h.id for h in hits]
    assert "fx-other-state" not in ids  # TN record dropped
    assert "fx-dialysis-go" in ids  # IN records kept
    assert ids[0] in ("fx-dialysis-pay", "fx-dialysis-go-guntur")


def test_district_filter(data_dir):
    q = fixture_embed_query(DIALYSIS_Q)
    assert "fx-dialysis-go-guntur" not in [h.id for h in search.rank_records(q, state="AP", district="Krishna")]
    assert "fx-dialysis-go-guntur" in [h.id for h in search.rank_records(q, state="AP", district="Guntur")]


def test_stop_type_need_filters(data_dir):
    q = fixture_embed_query(DIALYSIS_Q)
    assert {h.record["stop"] for h in search.rank_records(q, state="AP", stops=["pay"])} == {"pay"}
    assert {h.record["record_type"] for h in search.rank_records(q, state="AP", record_types=["helpline"])} == {"helpline"}
    assert all("heart" in h.record["needs"] or "any" in h.record["needs"] for h in search.rank_records(q, state="AP", need="heart"))


def test_main_need_from_need_vectors(data_dir):
    sims = search.need_sims_for(fixture_embed_query(DIALYSIS_Q))
    assert search.main_need(sims) == "dialysis"
    assert search.main_need(search.need_sims_for(fixture_embed_query("heart operation money"))) == "heart"
    assert search.main_need(sims, forced="heart") == "heart"


def test_general_need_gives_way_within_margin():
    # Found in review: main need was a vote over the top 5, not the spec.
    assert search.main_need({"surgery": 0.80, "heart": 0.70, "dialysis": 0.50}) == "heart"
    assert search.main_need({"surgery": 0.80, "heart": 0.60}) == "surgery"  # more than 0.12 away
    assert search.main_need({"any": 0.99, "heart": 0.4}) == "heart"


def test_score_uses_need_similarity(data_dir):
    # (record_sim + 0.7 n) / 1.7, plus the small lift for records tagged with the main need.
    q = fixture_embed_query(DIALYSIS_Q)
    sims = search.need_sims_for(q)
    for h in search.rank_records(q, state="AP"):
        known = [sims[n] for n in h.record["needs"] if n in sims]
        n = max(known) if known else float(np.median(list(sims.values())))
        lift = search.MAIN_NEED_BONUS if "dialysis" in h.record["needs"] else 0.0
        assert abs(h.score - ((h.record_sim + 0.7 * n) / 1.7 + lift)) < 1e-5


def test_any_record_is_only_a_call_fallback(data_dir, fixture_model):
    # Found in review: records tagged "any" were put in the route as "match".
    r = search.search("heart operation money", state="AP")
    route = {s["stop"]: s["records"] for s in r["route"]}
    assert r["need"]["id"] == "heart"
    assert [e["id"] for e in route["pay"]] == ["fx-heart-pay"]
    assert route["go"] == [] and route["carry"] == []
    assert route["call"][0]["id"] == "fx-any-helpline"
    assert route["call"][0]["via"] == "linked" and route["call"][0]["linked_from"] is None
    for stop in route.values():
        for e in stop:
            assert e["via"] != "match" or "heart" in e["record"]["needs"]


def test_dialysis_and_kidney_same_need_exact_first(data_dir):
    hits = search.rank_records(fixture_embed_query(DIALYSIS_Q), state="AP")
    built = search.build_route(hits, None, need="kidney")
    route = {s["stop"]: s["records"] for s in built["route"]}
    assert route["pay"][0]["id"] == "fx-dialysis-pay"  # tagged kidney too
    assert route["carry"][0]["id"] == "fx-dialysis-docs" and route["carry"][0]["via"] == "match"
    assert {e["id"] for e in route["go"]} <= {"fx-dialysis-go", "fx-dialysis-go-guntur"}


def test_missing_need_vectors_refuses(client, data_dir, fixture_model):
    from conftest import write_fixture_vectors

    records = json.loads((data_dir / "records.json").read_text(encoding="utf-8"))
    write_fixture_vectors(data_dir, records, with_needs=False)
    search.STORE._sig = None
    r = client.post("/api/search", json={"query": "dialysis", "lang": "en", "state": "AP"})
    assert r.status_code == 503 and r.json()["error"]["code"] == "vectors_missing"
    h = client.get("/api/health").json()
    assert h["vectors_ready"] is False and h["vectors_stale"] is True


def test_route_has_four_stops_and_linked_fill(data_dir, fixture_model):
    (data_dir / "threshold.json").write_text(json.dumps({"default": 0.5, "by_script": {"latin": 0.5}}))
    # Make the documents record general, so the carry stop can only be filled through related_ids.
    recs = json.loads((data_dir / "records.json").read_text(encoding="utf-8"))
    for rec in recs:
        if rec["id"] == "fx-dialysis-docs":
            rec["needs"] = ["any"]
    (data_dir / "records.json").write_text(json.dumps(recs, ensure_ascii=False), encoding="utf-8")
    search.STORE._sig = None
    r = search.search(DIALYSIS_Q, state="AP")
    assert r["match"] == "found" and r["mode"] == "live" and r["cutoff"] == 0.5
    assert [s["stop"] for s in r["route"]] == STOPS
    route = {s["stop"]: s["records"] for s in r["route"]}
    assert all(e["via"] == "match" for e in route["pay"] + route["go"])
    assert len(route["go"]) <= 2
    carry = route["carry"][0]
    assert carry["id"] == "fx-dialysis-docs" and carry["via"] == "linked" and carry["linked_from"] == "fx-dialysis-pay"
    assert route["call"][0]["id"] == "fx-kidney-helpline" and route["call"][0]["via"] == "match"  # kidney = dialysis
    assert r["need"]["id"] == "dialysis" and r["need"]["label"]["te"]
    assert all(x["score"] >= 0.5 for x in r["results"])


def test_no_cutoff_and_related_helpline(data_dir, fixture_model):
    r = search.search(DIALYSIS_Q, state="AP")  # no threshold file: no cutoff
    assert r["cutoff"] is None
    call = {s["stop"]: s["records"] for s in r["route"]}["call"]
    # dialysis main need; the kidney helpline is the same need, so it is a match before any fallback
    assert call[0]["id"] == "fx-kidney-helpline" and call[0]["via"] == "match"


def test_no_match(data_dir, fixture_model):
    (data_dir / "threshold.json").write_text(json.dumps({"default": 0.5, "by_script": {}}))
    r = search.search("weather forecast tomorrow", state="AP")
    assert r["match"] == "none"
    assert all(s["records"] == [] for s in r["route"])
    assert r["results"] == [] and len(r["nearest"]) == 3


def test_cutoff_by_script(data_dir):
    t = {"default": 0.3, "by_script": {"latin": 0.4, "telugu": 0.2, "devanagari": 0.25}}
    assert search.cutoff_for("dialysis", t) == 0.4
    assert search.cutoff_for("అమ్మకి డయాలసిస్", t) == 0.2
    assert search.cutoff_for("दादी को मोतियाबिंद", t) == 0.25
    assert search.cutoff_for("dialysis", None) is None


@pytest.mark.parametrize(
    "text",
    ["call 9876543210 about dialysis", "call +91 98765 43210 dialysis", "aadhaar 1234 5678 9012 dialysis",
     "aadhaar 123456789012 dialysis", "mail ravi.k@example.com dialysis", "ph 040-23456789 dialysis"],
)
def test_personal_details_removed_before_model(data_dir, monkeypatch, text):
    seen = []
    monkeypatch.setattr(param2, "embed_question", lambda parts: np.stack([seen.append(t) or fixture_embed_query(t) for t in parts]))
    r = search.search(text, state="AP")
    assert r["removed_personal_details"] is True
    assert not any(ch.isdigit() for ch in seen[0]) and "@" not in seen[0]
    assert "dialysis" in seen[0]


def test_plain_question_not_flagged(data_dir, fixture_model):
    assert search.search("dialysis for 2 years", state="AP")["removed_personal_details"] is False


# ------------------------------------------------------------------- api
def test_health_and_meta(client):
    h = client.get("/api/health").json()
    assert h["ok"] is True and h["vectors_ready"] is True and h["vectors_stale"] is False and h["records"] == 8
    assert set(h["model"]) == {"model", "mode", "dimensions"}
    m = client.get("/api/meta").json()
    assert {"states", "needs", "stops", "record_types", "languages", "examples", "dataset"} <= set(m)
    assert m["states"][0]["id"] == "AP" and len(m["examples"]) == 8
    assert m["dataset"]["records"] == 8 and m["dataset"]["checked_on"] == "2026-12-17"


def test_search_endpoint(client, fixture_model):
    r = client.post("/api/search", json={"query": DIALYSIS_Q, "lang": "en", "state": "AP"})
    assert r.status_code == 200
    body = r.json()
    assert set(body) == {"query_id", "mode", "recorded_at", "match", "need", "route", "results", "nearest", "passages", "cutoff",
                         "removed_personal_details", "timing_ms"}
    assert body["results"][0]["rank"] == 1


@pytest.mark.parametrize("payload", [{"query": "", "lang": "en", "state": "AP"}, {"query": "x", "lang": "fr", "state": "AP"},
                                     {"query": "x", "lang": "en", "state": "ZZ"}, {"lang": "en", "state": "AP"},
                                     {"query": "x" * 1001, "lang": "en", "state": "AP"}])
def test_bad_query(client, fixture_model, payload):
    r = client.post("/api/search", json=payload)
    assert r.status_code == 422 and r.json()["error"]["code"] == "bad_query"


def test_rate_limit(client, fixture_model):
    for _ in range(30):
        assert client.post("/api/search", json={"query": "dialysis", "lang": "en", "state": "AP"}).status_code == 200
    r = client.post("/api/search", json={"query": "dialysis", "lang": "en", "state": "AP"})
    assert r.status_code == 429 and r.json()["error"]["code"] == "rate_limited"


def test_model_errors_map_to_503(client, monkeypatch):
    monkeypatch.setenv("BHARATGEN_API_KEY", "")
    r = client.post("/api/search", json={"query": "dialysis", "lang": "en", "state": "AP"})
    assert r.status_code == 503 and r.json()["error"]["code"] == "model_not_configured"
    monkeypatch.setenv("BHARATGEN_API_KEY", FIXTURE_KEY)

    def boom(*a, **k):
        raise httpx.ConnectError("down")

    monkeypatch.setattr(httpx, "post", boom)
    r = client.post("/api/search", json={"query": "dialysis", "lang": "en", "state": "AP"})
    assert r.status_code == 503 and r.json()["error"]["code"] == "model_unavailable"


def test_recorded_mode(client, data_dir, monkeypatch, fixture_model):
    live = search.search(DIALYSIS_Q, state="AP")
    saved = {"recorded_at": "2026-12-17T10:00:00+00:00", "examples": [
        {"id": "ex1", "lang": "en", "state": "AP", "text": DIALYSIS_Q, "recorded_at": "2026-12-17T10:00:00+00:00", "response": live}]}
    (data_dir / "recorded_examples.json").write_text(json.dumps(saved))

    def down(t):
        raise param2.Param2Error("unreachable", "down")

    monkeypatch.setattr(param2, "embed_query", down)
    search._recent.clear()  # a restarted app has no recent answers in memory
    r = client.post("/api/search", json={"query": "  " + DIALYSIS_Q + " ", "lang": "en", "state": "AP"}).json()
    assert r["mode"] == "recorded" and r["recorded_at"] == "2026-12-17T10:00:00+00:00"
    assert r["results"][0]["id"] == live["results"][0]["id"]
    r = client.post("/api/search", json={"query": "some other question", "lang": "en", "state": "AP"})
    assert r.status_code == 503
    with pytest.raises(search.SearchError):  # search() itself never uses recordings unless asked
        search.search(DIALYSIS_Q, state="AP")


def test_missing_files(client, data_dir, fixture_model):
    (data_dir / "vectors.npz").unlink()
    h = client.get("/api/health").json()
    assert h["vectors_ready"] is False
    r = client.post("/api/search", json={"query": "dialysis", "lang": "en", "state": "AP"})
    assert r.status_code == 503 and r.json()["error"]["code"] == "vectors_missing"
    (data_dir / "records.json").unlink()
    assert client.get("/api/health").json()["records"] == 0
    assert client.get("/api/records").json() == []
    assert client.get("/api/evaluation").status_code == 404


def test_vectors_stale(client, data_dir):
    recs = json.loads((data_dir / "records.json").read_text())
    recs[0]["title"]["en"] = "Changed title"
    (data_dir / "records.json").write_text(json.dumps(recs))
    assert client.get("/api/health").json()["vectors_stale"] is True


def test_records_list_and_detail(client):
    all_ap = client.get("/api/records", params={"state": "AP"}).json()
    assert "fx-other-state" not in [r["id"] for r in all_ap]
    assert [r["id"] for r in client.get("/api/records", params={"q": "guntur"}).json()] == ["fx-dialysis-go-guntur"]
    assert {r["stop"] for r in client.get("/api/records", params={"stop": "call"}).json()} == {"call"}
    assert {r["record_type"] for r in client.get("/api/records", params={"type": "documents"}).json()} == {"documents"}
    d = client.get("/api/records/fx-dialysis-pay").json()
    assert d["record"]["id"] == "fx-dialysis-pay" and {r["id"] for r in d["related"]} == {"fx-dialysis-docs", "fx-kidney-helpline"}
    nf = client.get("/api/records/nope")
    assert nf.status_code == 404 and nf.json()["error"]["code"] == "not_found"


def test_feedback_without_question_text(client, data_dir, tmp_path):
    r = client.post("/api/feedback", json={"record_id": "fx-dialysis-pay", "query_id": "abc", "useful": False,
                                           "reason": "wrong district, call me 9876543210", "query": "SECRET QUESTION TEXT"})
    assert r.status_code == 204
    r = client.post("/api/feedback", json={"record_id": None, "query_id": "abc", "useful": True})
    assert r.status_code == 204
    lines = (tmp_path / "var" / "feedback.jsonl").read_text().splitlines()
    first = json.loads(lines[0])
    assert first["useful"] == "no" and first["record_id"] == "fx-dialysis-pay" and "time" in first
    text = "\n".join(lines)
    assert "SECRET QUESTION TEXT" not in text and "9876543210" not in text and "testclient" not in text


def test_evaluation_endpoint(client, tmp_path):
    assert client.get("/api/evaluation").json()["error"]["code"] == "not_found"
    (tmp_path / "results.json").write_text(json.dumps({"top1": 0.5}))
    assert client.get("/api/evaluation").json() == {"top1": 0.5}


def test_frontend_fallback(client, tmp_path):
    dist = tmp_path / "dist"
    dist.mkdir()
    (dist / "index.html").write_text("<html>CareRoute</html>")
    assert "CareRoute" in client.get("/records/some-page").text
    assert client.get("/api/unknown").status_code == 404


def test_key_never_shown(client, monkeypatch):
    def leaky(*a, **k):
        return httpx.Response(401, json={"echo": FIXTURE_KEY}, request=httpx.Request("POST", "https://x"))

    monkeypatch.setattr(httpx, "post", leaky)
    bodies = [
        client.get("/api/health").text,
        client.get("/api/meta").text,
        client.get("/api/records").text,
        client.get("/api/records/fx-dialysis-pay").text,
        client.get("/api/evaluation").text,
        client.post("/api/search", json={"query": "dialysis", "lang": "en", "state": "AP"}).text,
        client.post("/api/search", json={"query": ""}).text,
        client.post("/api/feedback", json={"query_id": "x", "useful": True}).text,
    ]
    for b in bodies:
        assert FIXTURE_KEY not in b


def test_build_records_script(tmp_path):
    d = tmp_path / "data"
    (d / "records").mkdir(parents=True)
    (d / "needs.json").write_text((ROOT / "data" / "needs.json").read_text())
    (d / "states.json").write_text((ROOT / "tests" / "backend" / "fixtures" / "states.json").read_text())
    recs = json.loads((ROOT / "tests" / "backend" / "fixtures" / "records.json").read_text())
    recs = [r for r in recs if r["state"] in ("AP", "IN")]
    recs[0]["related_ids"].append("fx-dropped-record")
    (d / "records" / "ap_schemes.json").write_text(json.dumps(recs, ensure_ascii=False))
    script = str(ROOT / "scripts" / "build_records.py")
    run = lambda *a: subprocess.run([sys.executable, script, "--data-dir", str(d), *a], capture_output=True, text=True)
    r = run()
    assert r.returncode == 1 and "in_cover.json: file is missing" in r.stderr
    r = run("--allow-partial")
    assert r.returncode == 0, r.stderr
    assert "fx-dropped-record" in r.stdout and "removed" in r.stdout
    out = json.loads((d / "records.json").read_text())
    assert [x["id"] for x in out] == sorted(x["id"] for x in out)
    assert all(x["language"] == "en" and x["content_text"].startswith(x["title"]["en"]) for x in out)
    assert "fx-dropped-record" not in out[[x["id"] for x in out].index("fx-dialysis-pay")]["related_ids"]
    recs.append(dict(recs[0]))  # duplicate id
    recs[1]["needs"] = ["not-a-need"]
    recs[2]["districts"] = ["Nowhere"]
    (d / "records" / "ap_schemes.json").write_text(json.dumps(recs, ensure_ascii=False))
    r = run("--allow-partial")
    assert r.returncode == 1
    assert "used again" in r.stderr and "not-a-need" in r.stderr and "Nowhere" in r.stderr


def test_unknown_district_and_bad_json_rejected(client, fixture_model):
    # Found in review: an unknown district was accepted and silently searched.
    r = client.post("/api/search", json={"query": "dialysis", "lang": "en", "state": "AP", "district": "Atlantis"})
    assert r.status_code == 422 and r.json()["error"]["code"] == "bad_query"
    r = client.post("/api/search", content=b'{"query":', headers={"content-type": "application/json"})
    assert r.status_code == 422 and r.json()["error"]["message"] == "The request is not valid JSON."


def test_missing_index_checked_before_model(data_dir, monkeypatch):
    # Found in review: the model was called (and its errors shown) before checking the index.
    (data_dir / "vectors.npz").unlink()
    search.STORE._sig = None
    calls = []
    monkeypatch.setattr(param2, "embed_query", lambda t: calls.append(t))
    with pytest.raises(search.SearchError) as err:
        search.search("dialysis", state="AP")
    assert err.value.code == "vectors_missing" and calls == []


def test_near_tie_goes_to_best_record_need():
    # Bug found by the reviewer on the live model: a dialysis question got main need "blood" by 0.003.
    sims = {"blood": 0.546, "dialysis": 0.543, "kidney": 0.51}
    assert search.main_need(sims) == "blood"
    assert search.main_need(sims, top_needs=["dialysis", "kidney"]) == "dialysis"
    assert search.main_need({"blood": 0.60, "dialysis": 0.54}, top_needs=["dialysis"]) == "blood"


def test_near_tie_never_brings_back_a_general_need():
    # Regression from the tie rule: "heart operation" went back to "surgery".
    sims = {"surgery": 0.60, "heart": 0.59}
    assert search.main_need(sims, top_needs=["surgery", "medicines"]) == "heart"


def test_long_question_is_also_compared_sentence_by_sentence():
    parts = search.question_parts("My mother needs dialysis. We live far away. What help is there?")
    assert parts[0].startswith("My mother") and len(parts) == 4
    assert search.question_parts("my mother needs dialysis") == ["my mother needs dialysis"]
    assert len(search.question_parts("అమ్మకి డయాలసిస్ కావాలి. డబ్బు లేదు సార్.")) == 3


def test_closest_sentence_decides_the_need(data_dir):
    rows = np.stack([fixture_embed_query("travel money town"), fixture_embed_query("dialysis")])
    one = search.need_sims_for(fixture_embed_query("dialysis"))
    both = search.need_sims_for(rows)
    assert both["dialysis"] == pytest.approx(one["dialysis"])


# ------------------------------------------------------------ all of India
def _add_records(data_dir, *changes):
    import json
    from careroute.records import content_text
    from conftest import write_fixture_vectors
    path = data_dir / "records.json"
    records = json.loads(path.read_text(encoding="utf-8"))
    for base_id, change in changes:
        rec = json.loads(json.dumps(next(r for r in records if r["id"] == base_id)))
        rec.update(change); rec["content_text"] = content_text(rec); records.append(rec)
    path.write_text(json.dumps(records, ensure_ascii=False), encoding="utf-8")
    write_fixture_vectors(data_dir, records)
    search.STORE._sig = None
    return records


def test_all_india_shows_no_state_records(data_dir):
    hits = search.rank_records(fixture_embed_query(DIALYSIS_Q), state="IN")
    assert hits and all(h.record["state"] == "IN" for h in hits)


def test_one_state_never_shows_another_states_records(data_dir):
    import json
    base = next(r["id"] for r in json.loads((data_dir / "records.json").read_text()) if r["state"] == "AP")
    _add_records(data_dir, (base, {"id": "tn-cover", "state": "TN", "districts": ["all"]}))
    ids = {h.id for h in search.rank_records(fixture_embed_query(DIALYSIS_Q), state="AP")}
    assert "tn-cover" not in ids
    assert {h.record["state"] for h in search.rank_records(fixture_embed_query(DIALYSIS_Q), state="TN")} <= {"IN", "TN"}


def test_scheme_is_hidden_where_it_does_not_run(data_dir):
    import json
    base = next(r["id"] for r in json.loads((data_dir / "records.json").read_text()) if r["state"] == "IN")
    _add_records(data_dir, (base, {"id": "in-not-in-wb", "excluded_states": ["WB"]}))
    q = fixture_embed_query(DIALYSIS_Q)
    assert "in-not-in-wb" in {h.id for h in search.rank_records(q, state="IN")}
    assert "in-not-in-wb" not in {h.id for h in search.rank_records(q, state="WB")}


def test_states_own_cover_is_always_in_who_can_pay(data_dir):
    import json
    base = next(r["id"] for r in json.loads((data_dir / "records.json").read_text()) if r["state"] == "IN")
    _add_records(data_dir, (base, {"id": "ka-cover", "state": "KA", "stop": "pay", "record_type": "coverage",
                                   "needs": ["surgery", "any"], "districts": ["all"], "related_ids": []}))
    q = fixture_embed_query(DIALYSIS_Q); hits = search.rank_records(q, state="KA")
    pay = next(s for s in search.build_route(hits, None, need="dialysis")["route"] if s["stop"] == "pay")
    assert "ka-cover" in [e["id"] for e in pay["records"]]


@pytest.mark.parametrize("text,script", [
    ("அப்பாவுக்கு டயாலிசிஸ்", "tamil"), ("বাবার টিবি", "bengali"), ("ਦਾਦੀ ਨੂੰ", "gurmukhi"), ("દાદાને", "gujarati"), ("ବାପା", "odia"),
    ("ತಂದೆಗೆ", "kannada"), ("അച്ഛന്", "malayalam"), ("امی کو", "arabic"), ("ᱵᱟᱵᱟ", "olchiki"), ("ꯏꯄꯥ", "meetei"), ("papa ko", "latin")])
def test_script_of_a_question(text, script):
    assert search.detect_script(text) == script


def test_language_files_join_the_india_records(tmp_path):
    import json, sys
    from conftest import ROOT
    sys.path.insert(0, str(ROOT / "scripts"))
    from build_records import add_languages
    (tmp_path / "lang").mkdir()
    (tmp_path / "lang" / "ta.json").write_text(json.dumps({"records": {"in-a": {"title": "தலைப்பு", "summary": "x", "steps": ["one"], "carry": []}}}))
    rec = {"id": "in-a", "state": "IN", "title": {"en": "T"}, "summary": {"en": "S"}, "steps": {"en": ["a", "b"]}, "carry": {"en": []}}
    warnings = []
    add_languages([rec], tmp_path, warnings)
    assert rec["title"]["ta"] == "தலைப்பு" and rec["translation_status"]["ta"] == "agent_reviewed"
    assert "ta" not in rec["steps"] and any("steps" in w for w in warnings)  # two steps in English, one in Tamil: left out


def test_record_with_a_concrete_benefit_comes_first_in_its_stop(data_dir):
    q = fixture_embed_query(DIALYSIS_Q)
    for stop in search.build_route(search.rank_records(q, state="AP"), None, need="dialysis")["route"]:
        shown = [bool(e["record"]["gives"]["en"].strip()) for e in stop["records"] if e["via"] == "match"]
        assert shown == sorted(shown, reverse=True)


def test_papers_come_from_the_schemes_in_the_route_when_no_paper_record_fits(data_dir):
    import json
    base = next(r["id"] for r in json.loads((data_dir / "records.json").read_text()) if r["state"] == "IN")
    _add_records(data_dir, (base, {"id": "ka-cover", "state": "KA", "stop": "pay", "record_type": "coverage", "needs": ["surgery", "any"],
                                   "districts": ["all"], "related_ids": [], "carry": {"en": ["Ration card"]}}))
    hits = [h for h in search.rank_records(fixture_embed_query(DIALYSIS_Q), state="KA") if h.record["stop"] != "carry"]
    for h in hits: h.record["related_ids"] = []
    carry = next(s for s in search.build_route(hits, None, need="dialysis")["route"] if s["stop"] == "carry")["records"]
    assert [e["id"] for e in carry] == ["ka-cover"] and carry[0]["linked_from"] is None


# ------------------------------------------------------------ official documents
def test_passages_are_shown_word_for_word_with_their_source(data_dir, fixture_model):
    import json
    (data_dir / "documents").mkdir()
    rows = [{"id": "doc-1", "text": "Dialysis is done three times a week.", "title": "FIXTURE page", "publisher": "FIXTURE", "url": "https://a.gov.in/1", "kind": "health"},
            {"id": "doc-2", "text": "Open on weekdays.", "title": "FIXTURE other", "publisher": "FIXTURE", "url": "https://a.gov.in/2", "kind": "hospital"}]
    (data_dir / "documents" / "passages.json").write_text(json.dumps({"opened_on": "2026-12-17", "passages": rows}))
    np.savez(data_dir / "doc_vectors.npz", ids=np.array(["doc-1", "doc-2"]), vectors=np.stack([fixture_embed_query("dialysis"), fixture_embed_query("heart")]))
    (data_dir / "threshold.json").write_text(json.dumps({"default": 99.0, "documents": 0.5}))
    r = search.search("dialysis", state="AP")
    assert r["match"] == "none"  # no scheme record is close enough here, but the document still answers
    assert [p["text"] for p in r["passages"]] == [rows[0]["text"]] and r["passages"][0]["url"] == "https://a.gov.in/1"


def test_no_documents_means_no_passages(data_dir, fixture_model):
    assert search.search(DIALYSIS_Q, state="AP")["passages"] == []


def test_medicine_doses_and_added_words_never_reach_the_passages():
    import sys
    from conftest import ROOT
    sys.path.insert(0, str(ROOT / "scripts"))
    from build_documents import passages
    plain = "Fever with severe headache and pain behind the eyes may be dengue. " * 4
    assert passages(plain, set()) == [plain.strip()]
    assert passages(plain + " Give paracetamol 500 mg every six hours.", set()) == []


@pytest.mark.parametrize("text", ["I want to die", "my brother talks about suicide", "मैं मरना चाहता हूँ", "ఆత్మహత్య చేసుకోవాలని ఉంది", "தற்கொலை எண்ணம் வருகிறது", "আমি মরে যেতে চাই", "jeena nahi hai", "خودکشی کے خیال"])
def test_crisis_words_always_bring_the_helpline(data_dir, fixture_model, text):
    import json
    base = next(r["id"] for r in json.loads((data_dir / "records.json").read_text()) if r["state"] == "IN")
    _add_records(data_dir, (base, {"id": "in-telemanas", "stop": "call", "record_type": "helpline", "needs": ["mental"], "related_ids": []}))
    (data_dir / "threshold.json").write_text(json.dumps({"default": 99.0}))
    r = search.search(text, state="AP")
    assert r["match"] == "found" and r["results"][0]["id"] == "in-telemanas" and r["passages"] == []


def test_ordinary_questions_are_not_treated_as_a_crisis():
    for text in ("my mother needs dialysis", "दादी को मोतियाबिंद है", "father died last year, pension?", "అమ్మకి డయాలసిస్ కావాలి"):
        assert not search._CRISIS.search(text), text
