"""Pick the no-match cutoff from evaluation/calibration.csv only and write data/threshold.json.

Rule (see metrics.choose_cutoff): for each script the app detects, take the best score of every
calibration question, then choose the value that best separates in-scope from out-of-scope
questions by balanced accuracy, lowest value on a tie. A script with fewer than 4 in-scope or
fewer than 4 out-of-scope calibration questions uses the default, which is the same rule applied
to all calibration questions together. Only evaluation/calibration.csv is read; test questions never are.

Run: .venv/bin/python evaluation/calibrate.py   (needs the live model)
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from metrics import EVAL_DIR, ROOT, cutoffs_by_script, detect_script, load_questions  # noqa: E402
from live import NotLive, best_score, get_search, run_many  # noqa: E402


def main() -> int:
    rows = load_questions(EVAL_DIR / "calibration.csv")
    search = get_search()
    try:  # group by the app's own script detector so the cutoff the app picks matches
        from careroute.search import detect_script as app_detect
    except ImportError:
        app_detect = detect_script
    for r in rows:
        found = app_detect(r["query_text"])
        if found != r["script"]:
            print(f"note: {r['query_id']} script column says {r['script']}, the app detects {found}; using {found}")
        r["script"] = found
    items = [{"text": r["query_text"], "state": r["state"] or "AP", "group": "calibration"} for r in rows]
    for r, o in zip(rows, run_many(search, items)):
        if "error" in o:
            print(f"FAILED on {r['query_id']}: {o['error']}", file=sys.stderr)
            return 2
        try:
            r["best_score"] = best_score(o["resp"])
        except NotLive as exc:
            print(f"FAILED on {r['query_id']}: {exc}", file=sys.stderr)
            return 2
        print(f"{r['query_id']} {r['script']:<10} {r['query_scope']:<3} best={r['best_score']:.4f}")
    out = cutoffs_by_script(rows)
    out["method"] = ("balanced accuracy between in-scope and out-of-scope best scores, lowest value on a tie; "
                     "a script needs 4 in-scope and 4 out-of-scope calibration questions for its own value")
    out["calibration_questions"] = len(rows)
    out["made_at"] = time.strftime("%Y-%m-%dT%H:%M:%S%z")
    path = ROOT / "data" / "threshold.json"
    if path.exists():  # keep the document cutoff that run_documents.py set
        old = json.loads(path.read_text(encoding="utf-8"))
        if "documents" in old:
            out["documents"] = old["documents"]
    path.write_text(json.dumps(out, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"wrote {path.relative_to(ROOT)}: default={out['default']} by_script={out['by_script']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
