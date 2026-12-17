"""Plain BM25 keyword baselines over data/records.json. No model, ordinary code.

Two indexes, same questions, same state filter as the app (state IN or the chosen state):
  bm25_en   English record text only (the same text the model embeds)
  bm25_all  English, Telugu and Hindi record text
Each baseline gets its own cutoff from calibration.csv with the same rule as calibrate.py,
so a fair "no match" decision is possible.
"""
from __future__ import annotations

import math
import re
import sys
import unicodedata
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from metrics import cutoffs_by_script, detect_script  # noqa: E402

# A token is a run of Latin letters/digits, or a run of letters of one Indian script
# including their vowel signs and viramas (\w alone would split words at those marks).
TOKEN_RE = re.compile(
    r"[0-9a-z]+|[\u0900-\u0963\u0966-\u097F]+"  # Latin, Devanagari (without the danda)
    r"|[\u0980-\u09FF]+|[\u0A00-\u0A7F]+|[\u0A80-\u0AFF]+|[\u0B00-\u0B7F]+"  # Bengali-Assamese, Gurmukhi, Gujarati, Odia
    r"|[\u0B80-\u0BFF]+|[\u0C00-\u0C7F]+|[\u0C80-\u0CFF]+|[\u0D00-\u0D7F]+"  # Tamil, Telugu, Kannada, Malayalam
    r"|[\u0620-\u064A\u064B-\u065F\u0670-\u06D3\u0750-\u077F\uFB50-\uFDFF\uFE70-\uFEFF]+"  # Perso-Arabic letters and marks
    r"|[\uABC0-\uABED]+|[\u1C5A-\u1C7D]+")  # Meetei Mayek, Ol Chiki letters
ZERO_WIDTH = dict.fromkeys(map(ord, "​‌‍﻿"), None)
EN_STOP = set("a an the and or of to in on for is are was be it at by with this that from as".split())


def tokenize(text: str) -> list[str]:
    t = unicodedata.normalize("NFC", text or "").lower().translate(ZERO_WIDTH)
    t = t.replace("़", "")          # drop nukta: people type ज for ज़
    t = t.replace("ँ", "ं")    # chandrabindu -> anusvara, common spelling variant
    return [w for w in TOKEN_RE.findall(t) if not (w.isascii() and (len(w) < 2 or w in EN_STOP))]


class BM25:
    def __init__(self, docs: list[list[str]], k1: float = 1.5, b: float = 0.75):
        self.k1, self.b = k1, b
        self.tf = [Counter(d) for d in docs]
        self.len = [len(d) for d in docs]
        self.avg = (sum(self.len) / len(docs)) if docs else 0.0
        df = Counter(w for d in docs for w in set(d))
        n = len(docs)
        self.idf = {w: math.log((n - c + 0.5) / (c + 0.5) + 1.0) for w, c in df.items()}

    def scores(self, query: list[str]) -> list[float]:
        out = []
        for tf, dl in zip(self.tf, self.len):
            s = 0.0
            for w in query:
                f = tf.get(w)
                if f:
                    s += self.idf[w] * f * (self.k1 + 1) / (f + self.k1 * (1 - self.b + self.b * dl / (self.avg or 1)))
            out.append(s)
        return out


def _texts(rec: dict, langs: tuple[str, ...]) -> str:
    parts = []
    for lang in langs:
        for field in ("title", "summary", "gives", "who", "caveat"):
            v = (rec.get(field) or {}).get(lang)
            if v:
                parts.append(v)
        for field in ("steps", "carry"):
            parts.extend((rec.get(field) or {}).get(lang) or [])
    parts.extend(rec.get("service_tags") or [])
    return " ".join(parts)


def english_text(rec: dict) -> str:
    # Same text the model embeds when records.json carries it.
    return rec.get("content_text") or _texts(rec, ("en",))


def all_language_text(rec: dict) -> str:
    """English plus every other language the record carries (te and hi, the state's language, data/lang/*)."""
    langs = set()
    for field in ("title", "summary", "gives", "who", "caveat", "steps", "carry"):
        v = rec.get(field)
        if isinstance(v, dict):
            langs |= {k for k in v if k != "en"}
    return english_text(rec) + " " + _texts(rec, tuple(sorted(langs)))


class Baseline:
    def __init__(self, name: str, records: list[dict], text_fn):
        self.name = name
        self.records = records
        self.index = BM25([tokenize(text_fn(r)) for r in records])
        self.cutoffs = None

    def rank(self, query: str, state: str, k: int = 5) -> list[tuple[str, float]]:
        sc = self.index.scores(tokenize(query))
        keep = [(r["id"], s) for r, s in zip(self.records, sc) if r.get("state") in ("IN", state)]
        keep.sort(key=lambda x: (-x[1], x[0]))
        return keep[:k]

    def calibrate(self, calib_rows: list[dict]) -> dict:
        rows = []
        for q in calib_rows:
            top = self.rank(q["query_text"], q["state"] or "AP", 1)
            rows.append({"script": detect_script(q["query_text"]), "query_scope": q["query_scope"],
                         "best_score": top[0][1] if top else 0.0})
        self.cutoffs = cutoffs_by_script(rows)
        return self.cutoffs

    def cutoff_for(self, query: str) -> float | None:
        if not self.cutoffs:
            return None
        return self.cutoffs["by_script"].get(detect_script(query), self.cutoffs["default"])

    def answer(self, query: str, state: str, k: int = 5) -> dict:
        top = self.rank(query, state, k)
        cut = self.cutoff_for(query)
        best = top[0][1] if top else 0.0
        turned_away = best <= 0.0 or (cut is not None and best < cut)
        return {"ranked": top, "turned_away": turned_away, "cutoff": cut,
                "returned_ids": [] if turned_away else [i for i, _ in top]}
