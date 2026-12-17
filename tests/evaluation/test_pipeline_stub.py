"""Runs run_eval.main() and fill_results end to end on FIXTURE records and a FIXTURE search stub,
writing only to a temp folder. Checks plumbing, not quality. Nothing here is a real result."""
import json
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "evaluation"))
sys.path.insert(0, str(ROOT / "scripts"))

import run_eval  # noqa: E402
import fill_results  # noqa: E402

FIXTURE_RECORDS = [  # FIXTURE
    {"id": "in-pmndp", "state": "IN", "title": {"en": "Free dialysis fixture"}, "content_text": "free dialysis kidney"},
    {"id": "ap-108", "state": "AP", "title": {"en": "Ambulance fixture"}, "content_text": "ambulance emergency call 108"},
    {"id": "in-telemanas", "state": "IN", "title": {"en": "Mental health line fixture"}, "content_text": "mental health phone line"},
]


def fixture_search(query, *, state, top_k=5, **_):  # FIXTURE stub, not a model
    if "dialysis" in query.lower():
        return {"mode": "live", "match": "found", "cutoff": 0.3, "timing_ms": {"model": 5, "rank": 1},
                "need": {"id": "dialysis"}, "route": [],
                "results": [{"id": "in-pmndp", "score": 0.61}, {"id": "ap-108", "score": 0.32}], "nearest": []}
    return {"mode": "live", "match": "none", "cutoff": 0.3, "timing_ms": {"model": 5, "rank": 1},
            "need": None, "route": [], "results": [], "nearest": [{"id": "ap-108", "score": 0.2}]}


def test_run_eval_end_to_end(tmp_path, monkeypatch):
    (tmp_path / "data").mkdir()
    (tmp_path / "evaluation").mkdir()
    (tmp_path / "data" / "records.json").write_text(json.dumps(FIXTURE_RECORDS), encoding="utf-8")
    for f in ("queries.csv", "calibration.csv"):
        shutil.copy(ROOT / "evaluation" / f, tmp_path / "evaluation" / f)
    monkeypatch.setattr(run_eval, "ROOT", tmp_path)
    monkeypatch.setattr(run_eval, "EVAL_DIR", tmp_path / "evaluation")
    monkeypatch.setattr(run_eval, "get_search", lambda: fixture_search)
    # Fixture language files (labelled as fixtures): one good, one broken.
    langs = tmp_path / "evaluation" / "languages"
    langs.mkdir()
    (langs / "ta.csv").write_text("query_id,query_text,query_language,script,expected_relevant_ids,query_scope,state,notes\n"
                                  "ta01,FIXTURE dialysis question,ta,latin,in-pmndp,in,IN,fixture\n"
                                  "ta02,FIXTURE weather question,ta,latin,,out,IN,fixture\n", encoding="utf-8")
    (langs / "kn.csv").write_text("not,a,question,file\n", encoding="utf-8")
    assert run_eval.main([]) == 0
    res = json.loads((tmp_path / "evaluation" / "results.json").read_text(encoding="utf-8"))
    assert res["test_size"]["total"] == 52 and res["test_size"]["out_of_scope"] == 8
    assert res["test_size"]["language_set"] == 2
    assert [r["code"] for r in res["languages"]["rows"]] == ["ta"]
    assert [b["language"] for b in res["languages"]["broken"]] == ["kn"]
    assert "hi" in {m["code"] for m in res["languages"]["missing"]} and "ta" not in {m["code"] for m in res["languages"]["missing"]}
    assert "ta" in res["languages_tested"]
    assert (tmp_path / "evaluation" / "runs" / "ta.json").exists() and (tmp_path / "evaluation" / "runs" / "main.json").exists()
    assert res["scoring_changes"]  # most planned ids are missing from the fixture
    cr = res["systems"]["careroute"]["all"]
    assert cr["out_of_scope_turned_away"] == 1.0  # stub turns away everything without "dialysis"
    md = (tmp_path / "evaluation" / "evaluation.md").read_text(encoding="utf-8")
    assert "Every failure" in md and "Test size" in md
    assert (tmp_path / "evaluation" / "results.csv").read_text(encoding="utf-8").count("\n") == 55

    readme = tmp_path / "README.md"
    readme.write_text("intro\n<!-- results:start -->\nold\n<!-- results:end -->\nend\n", encoding="utf-8")
    tables = fill_results.build_tables(res)
    assert fill_results.fill(readme, tables)
    text = readme.read_text(encoding="utf-8")
    assert "old" not in text and "Right record first" in text and text.endswith("end\n")
    assert "Kept fully separate" in text and "| **All** |" in text


def test_run_eval_refuses_recorded(tmp_path, monkeypatch):
    (tmp_path / "data").mkdir()
    (tmp_path / "evaluation").mkdir()
    (tmp_path / "data" / "records.json").write_text(json.dumps(FIXTURE_RECORDS), encoding="utf-8")
    for f in ("queries.csv", "calibration.csv"):
        shutil.copy(ROOT / "evaluation" / f, tmp_path / "evaluation" / f)
    monkeypatch.setattr(run_eval, "ROOT", tmp_path)
    monkeypatch.setattr(run_eval, "EVAL_DIR", tmp_path / "evaluation")
    monkeypatch.setattr(run_eval, "get_search", lambda: (lambda q, **k: dict(fixture_search(q, **k), mode="recorded")))
    assert run_eval.main([]) == 2
    assert not (tmp_path / "evaluation" / "results.json").exists()
