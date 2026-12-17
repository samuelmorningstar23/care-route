"""Close paraphrases of tuning questions are left out of every score."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "evaluation"))

import run_eval  # noqa: E402


def test_patterns_and_exact_copies_are_flagged():
    qs = [{"query_id": "ta/ta-2", "query_text": "anything"}, {"query_id": "ta/ta-3", "query_text": "something new"},
          {"query_id": "q41", "query_text": "x"}, {"query_id": "q99", "query_text": "Cancer medicines cost too much every month"}]
    flagged = run_eval.not_held_out(qs)
    assert "ta/ta-2" in flagged and "q41" in flagged
    assert "ta/ta-3" not in flagged
    assert "q99" in flagged and "exact copy" in flagged["q99"]


def test_flagged_rows_leave_every_system_view():
    row = {"query_id": "x", "query_scope": "in", "expected": ["a"], "error": None, "not_held_out": "paraphrase",
           "turned_away": False, "returned_ids": ["a"], "ranked_ids": ["a"],
           "bm25_en": {"turned_away": False, "returned_ids": ["a"], "ranked_ids": ["a"]},
           "bm25_all": {"turned_away": False, "returned_ids": ["a"], "ranked_ids": ["a"]}}
    for name in run_eval.SYSTEM_NAMES:
        assert run_eval.system_view([row], name) == []
