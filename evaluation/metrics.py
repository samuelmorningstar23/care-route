"""Shared helpers for the CareRoute evaluation: question loading, script detection,
metric formulas and the cutoff rule. Plain Python, no model calls."""
from __future__ import annotations

import csv
import json
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
EVAL_DIR = ROOT / "evaluation"
# Unicode blocks for every script used by the 23 languages. Assamese and Bengali share one.
SCRIPT_RANGES = [
    ("devanagari", 0x0900, 0x097F), ("bengali", 0x0980, 0x09FF), ("gurmukhi", 0x0A00, 0x0A7F),
    ("gujarati", 0x0A80, 0x0AFF), ("odia", 0x0B00, 0x0B7F), ("tamil", 0x0B80, 0x0BFF),
    ("telugu", 0x0C00, 0x0C7F), ("kannada", 0x0C80, 0x0CFF), ("malayalam", 0x0D00, 0x0D7F),
    ("arabic", 0x0600, 0x06FF), ("arabic", 0x0750, 0x077F), ("arabic", 0xFB50, 0xFDFF), ("arabic", 0xFE70, 0xFEFF),
    ("meetei", 0xABC0, 0xABFF), ("olchiki", 0x1C50, 0x1C7F),
]
SCRIPTS = ("latin", "telugu", "devanagari")  # always written to threshold.json; other scripts when calibration has them
MIN_IN_SCOPE = 4   # a script needs at least this many in-scope calibration questions
MIN_OUT_SCOPE = 4  # and this many out-of-scope ones, or it uses the default cutoff


def add_backend_to_path() -> None:
    p = str(ROOT / "src" / "backend")
    if p not in sys.path:
        sys.path.insert(0, p)


def load_questions(path: Path) -> list[dict]:
    with open(path, encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    for r in rows:
        r["expected"] = [x.strip() for x in (r.get("expected_relevant_ids") or "").split(";") if x.strip()]
    return rows


def detect_script(text: str) -> str:
    """Count letters by Unicode block (SCRIPT_RANGES) and return the script with the most."""
    counts: dict[str, int] = {}
    for ch in text:
        cp = ord(ch)
        if ch.isascii() and ch.isalpha():
            counts["latin"] = counts.get("latin", 0) + 1
            continue
        for name, lo, hi in SCRIPT_RANGES:
            if lo <= cp <= hi:
                counts[name] = counts.get(name, 0) + 1
                break
    if not counts:
        return "latin"
    return max(counts, key=lambda k: (counts[k], k))


def language_group(lang: str) -> str:
    return "roman" if lang.endswith("-Latn") else lang


def load_record_ids(path: Path | None = None) -> set[str] | None:
    path = path or ROOT / "data" / "records.json"
    if not path.exists():
        return None
    return {r["id"] for r in json.loads(path.read_text(encoding="utf-8"))}


def prune_expected(questions: list[dict], known_ids: set[str] | None) -> list[str]:
    """Drop expected ids that are not in records.json. Returns printable change lines."""
    changes = []
    if known_ids is None:
        return changes
    for q in questions:
        missing = [x for x in q["expected"] if x not in known_ids]
        if missing:
            q["expected"] = [x for x in q["expected"] if x in known_ids]
            q["dropped_expected"] = missing
            changes.append(f"{q['query_id']}: removed {', '.join(missing)} (not in data/records.json)")
            if q["query_scope"] == "in" and not q["expected"]:
                changes.append(f"{q['query_id']}: no expected ids left, left out of relevance scores")
    return changes


# ---- per-question formulas -------------------------------------------------

def top1(returned: list[str], expected: list[str]) -> float:
    return 1.0 if returned and returned[0] in set(expected) else 0.0


def hit_at(returned: list[str], expected: list[str], k: int = 3) -> float:
    exp = set(expected)
    return 1.0 if any(r in exp for r in returned[:k]) else 0.0


def recall_at(returned: list[str], expected: list[str], k: int = 5) -> float:
    exp = set(expected)
    if not exp:
        return 0.0
    return len(exp & set(returned[:k])) / len(exp)


def summarise(rows: list[dict], ids_key: str = "returned_ids") -> dict:
    """rows carry query_scope, expected, turned_away (bool) and a list under ids_key.
    Relevance metrics use in-scope rows that still have expected ids."""
    scored = [r for r in rows if r["query_scope"] == "in" and r["expected"]]
    ins = [r for r in rows if r["query_scope"] == "in"]
    outs = [r for r in rows if r["query_scope"] == "out"]

    def mean(xs):
        return round(sum(xs) / len(xs), 4) if xs else None

    return {
        "n_scored": len(scored),
        "n_in_scope": len(ins),
        "n_out_of_scope": len(outs),
        "top1": mean([top1(r[ids_key], r["expected"]) for r in scored]),
        "hit_at_3": mean([hit_at(r[ids_key], r["expected"], 3) for r in scored]),
        "recall_at_5": mean([recall_at(r[ids_key], r["expected"], 5) for r in scored]),
        "out_of_scope_turned_away": mean([1.0 if r["turned_away"] else 0.0 for r in outs]),
        # over in-scope questions that still have an expected record in records.json
        "in_scope_wrongly_turned_away": mean([1.0 if r["turned_away"] else 0.0 for r in scored]),
    }


FIRST_GROUPS = ("en", "te", "hi", "roman")


def group_order(rows: list[dict]) -> list[str]:
    """Language groups present in rows: en, te, hi, roman first, then the rest alphabetically."""
    present = {language_group(r["query_language"]) for r in rows}
    return [g for g in FIRST_GROUPS if g in present] + sorted(present - set(FIRST_GROUPS))


def summarise_by_language(rows: list[dict], ids_key: str = "returned_ids") -> dict:
    out = {"all": summarise(rows, ids_key)}
    for g in group_order(rows):
        out[g] = summarise([r for r in rows if language_group(r["query_language"]) == g], ids_key)
    return out


def timing_summary(ms: list[float]) -> dict:
    if not ms:
        return {"median_ms": None, "slowest_ms": None, "n": 0}
    return {"median_ms": round(statistics.median(ms), 1), "slowest_ms": round(max(ms), 1), "n": len(ms)}


# ---- cutoff rule -----------------------------------------------------------

def choose_cutoff(in_scores: list[float], out_scores: list[float]) -> float | None:
    """Pick the cutoff that best separates in-scope best scores from out-of-scope best scores.

    Candidates are the midpoints between neighbouring distinct scores, plus one value just
    below the lowest score and one just above the highest. For each candidate t, a question
    is kept when its best score >= t. We take the t with the highest balanced accuracy:
        (share of in-scope kept + share of out-of-scope turned away) / 2
    Balanced accuracy is used so the larger group does not dominate. On a tie we take the
    lowest t, because turning away a real health need costs a family more than showing an
    extra weak match (which the app still labels with its score).
    Returns None when either group is empty."""
    if not in_scores or not out_scores:
        return None
    vals = sorted(set(in_scores) | set(out_scores))
    cands = [vals[0] - 1e-6] + [(a + b) / 2 for a, b in zip(vals, vals[1:])] + [vals[-1] + 1e-6]
    best_t, best_acc = None, -1.0
    for t in cands:
        kept = sum(1 for s in in_scores if s >= t) / len(in_scores)
        refused = sum(1 for s in out_scores if s < t) / len(out_scores)
        acc = (kept + refused) / 2
        if acc > best_acc + 1e-12:
            best_t, best_acc = t, acc
    return round(best_t, 6)


def cutoffs_by_script(rows: list[dict]) -> dict:
    """rows carry script, query_scope and best_score. Returns threshold.json content."""
    all_in = [r["best_score"] for r in rows if r["query_scope"] == "in"]
    all_out = [r["best_score"] for r in rows if r["query_scope"] == "out"]
    default = choose_cutoff(all_in, all_out)
    by_script, notes = {}, {}
    seen = sorted({r["script"] for r in rows} - set(SCRIPTS))
    for s in (*SCRIPTS, *seen):
        ins = [r["best_score"] for r in rows if r["script"] == s and r["query_scope"] == "in"]
        outs = [r["best_score"] for r in rows if r["script"] == s and r["query_scope"] == "out"]
        if len(ins) >= MIN_IN_SCOPE and len(outs) >= MIN_OUT_SCOPE:
            by_script[s] = choose_cutoff(ins, outs)
            notes[s] = f"own value from {len(ins)} in-scope and {len(outs)} out-of-scope questions"
        else:
            by_script[s] = default
            notes[s] = f"default used: only {len(ins)} in-scope and {len(outs)} out-of-scope questions"
    return {"default": default, "by_script": by_script, "notes": notes}
