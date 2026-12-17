"""Metric formulas checked on tiny hand-worked cases. The search stub here is a test fixture
and lives only under tests/."""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "evaluation"))

import metrics as M  # noqa: E402
from keyword_baseline import BM25, tokenize  # noqa: E402
from live import NotLive, best_score, ranked, run_live  # noqa: E402


def test_top1():
    assert M.top1(["a", "b"], ["a"]) == 1.0
    assert M.top1(["b", "a"], ["a"]) == 0.0
    assert M.top1([], ["a"]) == 0.0  # turned away counts as a miss


def test_hit_at_3():
    assert M.hit_at(["x", "y", "a", "b"], ["a"], 3) == 1.0
    assert M.hit_at(["x", "y", "z", "a"], ["a"], 3) == 0.0


def test_recall_at_5():
    # expected {a,b,c,d}; first five hold a and c -> 2/4
    assert M.recall_at(["a", "x", "c", "y", "z", "b"], ["a", "b", "c", "d"], 5) == 0.5
    assert M.recall_at(["a"], [], 5) == 0.0


def _row(scope, expected, returned, away, lang="en"):
    return {"query_scope": scope, "expected": expected, "returned_ids": returned,
            "turned_away": away, "query_language": lang}


def test_summarise_hand_worked():
    rows = [
        _row("in", ["a"], ["a", "b"], False),          # top1 1, hit 1, recall 1
        _row("in", ["a", "b"], ["x", "y", "b"], False),  # top1 0, hit 1, recall 0.5
        _row("in", ["c"], [], True),                    # turned away: 0, 0, 0
        _row("out", [], [], True),                      # correctly turned away
        _row("out", [], ["z"], False),                  # not turned away
    ]
    s = M.summarise(rows)
    assert s["top1"] == round(1 / 3, 4)
    assert s["hit_at_3"] == round(2 / 3, 4)
    assert s["recall_at_5"] == 0.5
    assert s["out_of_scope_turned_away"] == 0.5
    assert s["in_scope_wrongly_turned_away"] == round(1 / 3, 4)


def test_language_groups():
    rows = [_row("in", ["a"], ["a"], False, "te-Latn"), _row("in", ["a"], ["b"], False, "hi-Latn"),
            _row("in", ["a"], ["a"], False, "te")]
    by = M.summarise_by_language(rows)
    assert by["roman"]["top1"] == 0.5 and by["te"]["top1"] == 1.0 and "en" not in by


def test_choose_cutoff_separates():
    # in-scope best scores 0.6, 0.7; out-of-scope 0.3, 0.4 -> midpoint between 0.4 and 0.6
    assert M.choose_cutoff([0.6, 0.7], [0.3, 0.4]) == 0.5


def test_choose_cutoff_tie_takes_lowest():
    # in {0.5, 0.8}, out {0.3, 0.6}. Candidates 0.4 and 0.7 both give balanced accuracy 0.75:
    # t=0.4 keeps 2/2 in, refuses 1/2 out; t=0.7 keeps 1/2 in, refuses 2/2 out. Lowest wins.
    assert M.choose_cutoff([0.5, 0.8], [0.3, 0.6]) == 0.4


def test_cutoff_falls_back_to_default():
    # A script needs 4 in-scope and 4 out-of-scope calibration questions for its own cutoff.
    rows = [{"script": "latin", "query_scope": "in", "best_score": s} for s in (0.6, 0.7, 0.65, 0.62)]
    rows += [{"script": "latin", "query_scope": "out", "best_score": s} for s in (0.3, 0.2, 0.25, 0.28)]
    rows += [{"script": "telugu", "query_scope": "in", "best_score": 0.55}]  # too few telugu
    rows += [{"script": "tamil", "query_scope": s, "best_score": v} for s, v in
             [("in", 0.5)] * 3 + [("out", 0.1)] * 4]  # 3 in-scope is too few
    out = M.cutoffs_by_script(rows)
    assert out["by_script"]["telugu"] == out["default"]
    assert out["by_script"]["tamil"] == out["default"]
    assert out["by_script"]["latin"] == 0.45


def test_detect_script_all_india():
    assert M.detect_script("ਪੰਜਾਬ ਵਿੱਚ ਹਸਪਤਾਲ") == "gurmukhi"
    assert M.detect_script("گردے کے مریض") == "arabic"
    assert M.detect_script("ஆபரேஷன் செய்யணும்") == "tamil"
    assert M.detect_script("অসমত হস্পিতাল") == "bengali"


def test_detect_script():
    assert M.detect_script("డయాలసిస్ ఎక్కడ") == "telugu"
    assert M.detect_script("डायलिसिस कहाँ") == "devanagari"
    assert M.detect_script("dialysis ekkada") == "latin"


def test_prune_expected():
    qs = [{"query_id": "q1", "query_scope": "in", "expected": ["a", "gone"]}]
    changes = M.prune_expected(qs, {"a"})
    assert qs[0]["expected"] == ["a"] and "gone" in changes[0]


def test_tokenize_keeps_indic_words_whole():
    assert tokenize("కిడ్నీ డయాలసిస్") == ["కిడ్నీ", "డయాలసిస్"]
    assert tokenize("ज़्यादा") == tokenize("ज्यादा")  # nukta dropped
    assert tokenize("హెచ్‌ఐవీ") == ["హెచ్ఐవీ"]  # zero width non-joiner removed
    assert tokenize("The dialysis, in AP") == ["dialysis", "ap"]


def test_bm25_hand_worked():
    idx = BM25([["dialysis", "free"], ["cancer"]])
    s = idx.scores(["dialysis"])
    assert s[0] > 0 and s[1] == 0


# ---- fixture stub for the live check -----------------------------------

def stub_search_live(q, state, top_k=5):  # FIXTURE, not a real model
    return {"mode": "live", "match": "found", "results": [{"id": "a", "score": 0.7}], "nearest": []}


def stub_search_recorded(q, state, top_k=5):  # FIXTURE
    return {"mode": "recorded", "match": "found", "results": [{"id": "a", "score": 0.7}], "nearest": []}


def stub_search_down(q, state, top_k=5):  # FIXTURE
    raise RuntimeError("model unreachable")


def test_run_live_accepts_live():
    resp, ms = run_live(stub_search_live, "q", "AP")
    assert ranked(resp) == [("a", 0.7)] and best_score(resp) == 0.7 and ms >= 0


@pytest.mark.parametrize("stub", [stub_search_recorded, stub_search_down])
def test_run_live_refuses_non_live(stub):
    with pytest.raises(NotLive):
        run_live(stub, "q", "AP")


def test_best_score_uses_nearest_when_turned_away():
    resp = {"mode": "live", "match": "none", "results": [], "nearest": [{"id": "b", "score": 0.31}]}
    assert best_score(resp) == 0.31 and ranked(resp) == [("b", 0.31)]
