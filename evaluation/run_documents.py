"""Check the document search with live Param 2. Questions were written before any result was seen.

  .venv/bin/python evaluation/run_documents.py

The "cal" questions set the cutoff for passages (data/threshold.json, "documents"). The "test" questions are
only scored. A passage counts as right when the document or passage is about the expected subject.
"""
from __future__ import annotations

import csv
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src" / "backend"))

from careroute import documents, search  # noqa: E402


def main() -> int:
    rows = list(csv.DictReader((ROOT / "evaluation" / "document_questions.csv").open(encoding="utf-8")))

    def ask(r):
        vectors = search._question_vectors(search.question_parts(r["question"]))
        return documents.find(vectors, state="IN", cutoff=None, limit=3)

    with ThreadPoolExecutor(8) as pool:
        found = list(pool.map(ask, rows))
    for r, f in zip(rows, found):
        r["best"] = f[0]["score"] if f else 0.0
        words = [w for w in r["expected_words"].split("|") if w]
        r["right"] = [any(w in " ".join((p["title"], p["publisher"], p["url"], p["text"])).lower() for w in words) for p in f]
        r["shown"] = [p["title"] for p in f]
    cal = [r for r in rows if r["split"] == "cal"]
    health, other = [r["best"] for r in cal if r["expected_words"]], [r["best"] for r in cal if not r["expected_words"]]
    tries = sorted({round(x - 0.0005, 4) for x in health + other})
    cutoff = max(tries, key=lambda c: (sum(x >= c for x in health) / len(health) + sum(x < c for x in other) / len(other), -c))
    path = ROOT / "data" / "threshold.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    data["documents"] = cutoff
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    test = [r for r in rows if r["split"] == "test"]
    asked, off = [r for r in test if r["expected_words"]], [r for r in test if not r["expected_words"]]
    out = {"run_at": datetime.now(ZoneInfo("Asia/Kolkata")).strftime("%Y-%m-%d %H:%M IST"), "cutoff": cutoff, "passages": len(documents._load()["passages"]), "pages": len({p["url"] for p in documents._load()["passages"]}),
           "health_questions": len(asked), "right_first": sum(bool(r["right"]) and r["right"][0] and r["best"] >= cutoff for r in asked),
           "right_in_three": sum(any(r["right"]) and r["best"] >= cutoff for r in asked), "wrongly_turned_away": sum(r["best"] < cutoff for r in asked),
           "off_topic_questions": len(off), "off_topic_turned_away": sum(r["best"] < cutoff for r in off),
           "detail": [{k: r[k] for k in ("id", "question", "best", "right", "shown")} for r in test]}
    (ROOT / "evaluation" / "documents.json").write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print({k: v for k, v in out.items() if k != "detail"})
    for r in test:
        print(f"  {r['best']:.3f} {'ok ' if (any(r['right']) and r['best'] >= cutoff) or (not r['expected_words'] and r['best'] < cutoff) else 'MISS'} {r['question'][:52]:52} | {r['shown'][0][:50] if r['shown'] else ''}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
