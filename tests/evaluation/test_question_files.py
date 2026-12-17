"""Checks the hand-written question files keep the shape the spec asks for."""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "evaluation"))
import metrics as M  # noqa: E402

DEMO = ("My mother needs dialysis. We live in a small town in Andhra Pradesh and cannot afford repeated "
        "travel. What government support or nearby services should we check?")


def _words(t):
    # Split on spaces and punctuation, not \w: Python's \w stops at Telugu and Hindi vowel signs,
    # which cut every Indic word into fragments and made this check meaningless for te and hi.
    return set(re.findall(r"[^\s,.?!।\"']+", t.lower()))


def test_counts_and_demo():
    q = M.load_questions(ROOT / "evaluation" / "queries.csv")
    c = M.load_questions(ROOT / "evaluation" / "calibration.csv")
    assert len(q) == 52 and len(c) == 28
    states = q[40:]  # q41-q52: one question per state in its own language, written 19:57 IST
    assert [r["state"] for r in states] == ["TN", "KA", "KL", "TS", "MH", "GJ", "WB", "OD", "PB", "AS", "RJ", "UP"]
    assert all(r["expected"][0] == r["state"].lower() + "-cover" for r in states)
    new_c = c[18:]  # c19-c28: ten all-India calibration questions, half in scope
    assert sum(r["query_scope"] == "in" for r in new_c) == 5 and sum(r["query_scope"] == "out" for r in new_c) == 5
    assert {r["query_language"] for r in new_c} == {"ta", "bn", "mr", "gu", "ur", "kn", "ml", "pa", "or", "as"}
    q = q[:40]
    ins = [r for r in q if r["query_scope"] == "in"]
    count = lambda lang: sum(r["query_language"] == lang for r in ins)  # noqa: E731
    assert count("en") == 9 and count("te") == 9 and count("hi") == 9
    assert sum(r["query_language"].endswith("-Latn") for r in ins) == 5
    assert sum(r["query_scope"] == "out" for r in q) == 8
    # changed 19:38: the demo question was used for tuning, so it must NOT be a test question.
    assert not any(r["query_text"] == DEMO for r in q + c)
    for r in q + c:
        assert (r["query_scope"] == "out") == (not r["expected"])
        assert M.detect_script(r["query_text"]) == r["script"], r["query_id"]


def test_no_overlap_between_files():
    q = M.load_questions(ROOT / "evaluation" / "queries.csv")
    c = M.load_questions(ROOT / "evaluation" / "calibration.csv")
    ids = [r["query_id"] for r in q + c]
    assert len(ids) == len(set(ids))
    for a in q:
        for b in c:
            wa, wb = _words(a["query_text"]), _words(b["query_text"])
            jac = len(wa & wb) / len(wa | wb)
            assert jac < 0.5, (a["query_id"], b["query_id"], jac)


def test_no_tuning_questions_in_test_or_calibration():
    """the spec (19:38): the demo question, data/examples.json and evaluation/practice.csv were used
    to choose the scoring settings. None of them, or a close copy, may be a test or calibration question."""
    import csv
    import json
    q = M.load_questions(ROOT / "evaluation" / "queries.csv")
    c = M.load_questions(ROOT / "evaluation" / "calibration.csv")
    tuning = [DEMO] + [e["text"] for e in json.loads((ROOT / "data" / "examples.json").read_text(encoding="utf-8"))]
    practice = ROOT / "evaluation" / "practice.csv"
    if practice.exists():
        tuning += [r["question"] for r in csv.DictReader(practice.open(encoding="utf-8"))]
    for r in q + c:
        for t in tuning:
            a, b = _words(r["query_text"]), _words(t)
            assert r["query_text"].strip() != t.strip(), r["query_id"]
            assert len(a & b) / len(a | b) < 0.5, (r["query_id"], t)
