"""Run the test questions (evaluation/queries.csv and every evaluation/languages/<code>.csv) through the
app's own careroute.search.search() and the two BM25 baselines. Writes evaluation/results.csv,
evaluation/results.json, evaluation/evaluation.md and one evaluation/runs/<group>.json per language file
(plus runs/main.json) as soon as that group finishes.

Searches run in a pool of 8 threads with 2 retries; results keep the original order. A question the
model still does not answer is listed as not answered, never dropped. Fails (exit 2) only if the live
model answers no question at all. Recorded answers are never scored. Run calibrate.py first.
Run: .venv/bin/python evaluation/run_eval.py          (add --limit N to run only N questions per set)
"""
from __future__ import annotations

import csv
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from metrics import (EVAL_DIR, ROOT, group_order, hit_at, language_group, load_questions,  # noqa: E402
                     prune_expected, recall_at, summarise, summarise_by_language, timing_summary, top1)
from live import WORKERS, get_search, ranked, run_many  # noqa: E402
from keyword_baseline import Baseline, all_language_text, english_text  # noqa: E402

METRIC_LABELS = [("top1", "Top-1 relevance"), ("hit_at_3", "Hit rate at 3"), ("recall_at_5", "Recall at 5"),
                 ("out_of_scope_turned_away", "Out of scope turned away"),
                 ("in_scope_wrongly_turned_away", "In scope wrongly turned away")]
FIXED_LABELS = {"all": "All", "roman": "Roman letters"}


def group_label(g: str) -> str:
    return FIXED_LABELS.get(g) or LANG_NAMES.get(g, g)


def title_copies(questions: list[dict], records: list[dict]) -> list[str]:
    titles = {}
    for r in records:
        for lang, t in (r.get("title") or {}).items():
            if t:
                titles[t.strip().lower()] = r["id"]
    return [f"{q['query_id']} copies the title of {titles[q['query_text'].strip().lower()]}"
            for q in questions if q["query_text"].strip().lower() in titles]


def tuning_overlap(questions: list[dict]) -> list[str]:
    """Test questions that also appear in a tuning file (evaluation/practice.csv, written by
    another lane for choosing scoring settings). They are still scored but flagged as not held out."""
    # Also checks data/examples.json (the demo question is ex1). the spec: all of these were used for tuning.
    norm = lambda t: " ".join((t or "").lower().split())  # noqa: E731
    seen = set()
    path = EVAL_DIR / "practice.csv"
    if path.exists():
        with open(path, encoding="utf-8", newline="") as f:
            seen |= {norm(r.get("question")) for r in csv.DictReader(f)}
    ex = ROOT / "data" / "examples.json"
    if ex.exists():
        import json as _json
        seen |= {norm(e.get("text")) for e in _json.loads(ex.read_text(encoding="utf-8"))}
    return [q["query_id"] for q in questions if norm(q["query_text"]) in seen]


def not_held_out(questions: list[dict]) -> dict[str, str]:
    """Test questions that repeat or closely paraphrase a tuning question. Exact copies are found by
    tuning_overlap(); close paraphrases, often translations, are listed by hand in evaluation/not_held_out.csv
    (column `pattern` is an fnmatch pattern on query_id, so */*-2 means question 2 of every language file).
    These questions are left out of every score, for all three systems, and listed by id in evaluation.md."""
    import fnmatch
    out = {qid: "exact copy of a question in evaluation/practice.csv or data/examples.json" for qid in tuning_overlap(questions)}
    path = EVAL_DIR / "not_held_out.csv"
    if path.exists():
        with open(path, encoding="utf-8", newline="") as f:
            pats = [r for r in csv.DictReader(f) if (r.get("pattern") or "").strip()]
        for q in questions:
            for r in pats:
                if q["query_id"] not in out and fnmatch.fnmatchcase(q["query_id"], r["pattern"].strip()):
                    out[q["query_id"]] = f"{r['reason']}; like {r['similar_to']}"
    return out


def pct(x):
    return "n/a" if x is None else f"{x * 100:.0f}%"


LANG_NAMES = {"as": "Assamese", "bn": "Bengali", "brx": "Bodo", "doi": "Dogri", "en": "English", "gu": "Gujarati",
              "hi": "Hindi", "kn": "Kannada", "ks": "Kashmiri", "kok": "Konkani", "mai": "Maithili", "ml": "Malayalam",
              "mni": "Manipuri", "mr": "Marathi", "ne": "Nepali", "or": "Odia", "pa": "Punjabi", "sa": "Sanskrit",
              "sat": "Santali", "sd": "Sindhi", "ta": "Tamil", "te": "Telugu", "ur": "Urdu"}  # 23 languages
LANG_DIR = EVAL_DIR / "languages"
RUNS_DIR = EVAL_DIR / "runs"
REQUIRED_COLUMNS = {"query_id", "query_text", "query_scope", "expected_relevant_ids"}
# Spellings of the scope column seen in language files; all mean the same as "in" and "out".
SCOPE_WORDS = {"in": "in", "in_scope": "in", "in-scope": "in", "in scope": "in", "inscope": "in",
               "out": "out", "out_of_scope": "out", "out-of-scope": "out", "out of scope": "out", "off-topic": "out",
               "off_topic": "out", "offtopic": "out"}


def load_language_files(lang_dir: Path | None = None) -> tuple[list[dict], list[str], list[dict]]:
    """Questions from evaluation/languages/<code>.csv. Returns (questions, missing codes, broken files).
    A file that is missing or broken is listed by name. Bad lines are left out and listed; good lines run."""
    lang_dir = lang_dir or EVAL_DIR / "languages"
    files = {p.stem: p for p in sorted(lang_dir.glob("*.csv"))} if lang_dir.is_dir() else {}
    missing = [c for c in LANG_NAMES if c not in files]
    questions, broken = [], []
    for code, path in files.items():
        name = f"evaluation/languages/{path.name}"
        try:
            rows = load_questions(path)
        except Exception as exc:  # unreadable file, bad encoding, bad CSV
            broken.append({"language": code, "file": name, "problems": [f"cannot read: {type(exc).__name__}: {exc}"]})
            continue
        problems = []
        if code not in LANG_NAMES:
            problems.append(f"{code} is not one of the 23 language codes")
        if not rows:
            problems.append("no questions")
        elif REQUIRED_COLUMNS - set(rows[0]):
            problems.append("missing columns: " + ", ".join(sorted(REQUIRED_COLUMNS - set(rows[0]))))
        if problems:
            broken.append({"language": code, "file": name, "problems": problems})
            continue
        good = []
        for line, r in enumerate(rows, start=2):
            bad = []
            r["query_scope"] = SCOPE_WORDS.get((r.get("query_scope") or "").strip().lower(), r.get("query_scope"))
            if not (r.get("query_text") or "").strip():
                bad.append("empty question")
            if r.get("query_scope") not in ("in", "out"):
                bad.append("query_scope is not in or out")
            elif r["query_scope"] == "in" and not r["expected"]:
                bad.append("in-scope question with no expected ids")
            if bad:
                problems.append(f"line {line} ({r.get('query_id') or 'no id'}): " + "; ".join(bad))
                continue
            r["lang_file"] = code
            r["source"] = name
            r["query_language"] = (r.get("query_language") or "").strip() or code
            r["state"] = (r.get("state") or "").strip() or "IN"
            r["query_id"] = f"{code}/{(r.get('query_id') or '').strip() or line}"
            good.append(r)
        if problems:
            broken.append({"language": code, "file": name, "problems": problems})
        questions += good
    return questions, missing, broken


def base_lang(lang: str) -> str:
    return (lang or "").split("-")[0]


def make_row(q: dict, outcome: dict, baselines) -> dict:
    row = dict(q)
    row["tries"] = outcome.get("tries")
    if "error" in outcome:
        row.update({"error": outcome["error"], "match": None, "cutoff": None, "ms": None, "model_ms": None,
                    "turned_away": None, "returned_ids": [], "ranked_ids": [], "ranked_scores": [], "need": None,
                    "route_ids": []})
    else:
        resp = outcome["resp"]
        rk = ranked(resp)
        matched = resp.get("match") == "found"
        row.update({
            "error": None, "match": resp.get("match"), "cutoff": resp.get("cutoff"), "ms": round(outcome["ms"], 1),
            "model_ms": (resp.get("timing_ms") or {}).get("model"), "turned_away": not matched,
            "returned_ids": [i for i, _ in rk] if matched else [],
            "ranked_ids": [i for i, _ in rk], "ranked_scores": [round(s, 4) for _, s in rk],
            "need": ((resp.get("need") or {}).get("id")),
            "route_ids": [x["id"] for st in resp.get("route") or [] for x in st.get("records") or []],
        })
    for b in baselines:
        a = b.answer(q["query_text"], q["state"])
        row[b.name] = {"returned_ids": a["returned_ids"], "ranked_ids": [i for i, _ in a["ranked"]],
                       "ranked_scores": [round(s, 3) for _, s in a["ranked"]], "turned_away": a["turned_away"]}
    return row


def system_view(rows: list[dict], name: str) -> list[dict]:
    """Rows as seen by one system. Only questions the live model answered, so every system gets the same questions."""
    ok = [r for r in rows if not r.get("error") and not r.get("not_held_out")]
    if name == "careroute":
        return ok
    return [dict(r, turned_away=r[name]["turned_away"], returned_ids=r[name]["returned_ids"],
                 ranked_ids=r[name]["ranked_ids"]) for r in ok]


SYSTEM_NAMES = ("careroute", "bm25_en", "bm25_all")


def three_systems(rows: list[dict]) -> dict:
    return {s: summarise(system_view(rows, s)) for s in SYSTEM_NAMES}


LANGUAGE_NOTE = ("Each language got the same five situations (dialysis, childbirth costs, an operation at 72, TB, cataract) and one "
                 "off-topic question (crop insurance), worded freshly in that language. Four of the five situations resemble questions we "
                 "used while building, so the first columns show that the language works, not accuracy on unseen needs. The last column "
                 "counts only the question kept fully separate.")


def language_counts(rows: list[dict]) -> dict:
    """Plain counts for one language. `all` covers every in-scope question, including those that resemble a
    practice or example question. `separate` covers only the questions kept fully apart from development."""
    live = [r for r in rows if not r.get("error")]
    asked = [r for r in live if r.get("expected")]
    off = [r for r in live if r["query_scope"].startswith("out")]
    first = lambda r, k: any(i in r["expected"] for i in (r.get("returned_ids") or [])[:k])
    apart = [r for r in asked if not r.get("not_held_out")]
    return {"all": len(asked), "all_first": sum(first(r, 1) for r in asked), "all_top3": sum(first(r, 3) for r in asked),
            "separate": len(apart), "separate_first": sum(first(r, 1) for r in apart),
            "off_topic": len(off), "off_topic_turned_away": sum(bool(r.get("turned_away")) for r in off)}


def language_table(rows: list[dict]) -> list[dict]:
    out = []
    for code in [c for c in LANG_NAMES] + sorted({r["lang_file"] for r in rows} - set(LANG_NAMES)):
        sub = [r for r in rows if r["lang_file"] == code]
        if not sub:
            continue
        out.append({"code": code, "name": LANG_NAMES.get(code, code), "questions": len(sub),
                    "answered_live": sum(not r.get("error") for r in sub), "errors": sum(bool(r.get("error")) for r in sub),
                    "counts": language_counts(sub), **three_systems(sub)})
    return out


def save_group(group: str, rows: list[dict], runs_dir: Path = RUNS_DIR) -> None:
    runs_dir.mkdir(parents=True, exist_ok=True)
    keep = ("query_id", "query_text", "query_language", "query_scope", "state", "expected", "error", "tries", "match",
            "cutoff", "ms", "turned_away", "returned_ids", "ranked_ids", "ranked_scores", "need", "route_ids", "not_held_out")
    data = {"group": group, "saved_at": now_ist(), "rows": [{k: r.get(k) for k in keep} for r in rows]}
    (runs_dir / f"{group}.json").write_text(json.dumps(data, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")


def now_ist() -> str:
    from datetime import datetime
    from zoneinfo import ZoneInfo
    return datetime.now(ZoneInfo("Asia/Kolkata")).strftime("%Y-%m-%d %H:%M IST")


def scoring_settings() -> dict:
    """Read from careroute/search.py so no setting is typed here by hand."""
    try:
        import careroute.search as S
    except Exception:
        return {}
    names = {"NEED_WEIGHT": "need_weight", "GENERAL_MARGIN": "general_margin", "MAIN_NEED_BONUS": "main_need_bonus",
             "MAX_PARTS": "max_sentences", "TIE_MARGIN": "tie_margin"}
    return {v: getattr(S, k) for k, v in names.items() if hasattr(S, k)}


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    limit = int(argv[argv.index("--limit") + 1]) if "--limit" in argv else None  # for quick checks only
    out_dir = Path(argv[argv.index("--out") + 1]) if "--out" in argv else EVAL_DIR  # quick checks write elsewhere
    out_dir.mkdir(parents=True, exist_ok=True)
    rec_path = ROOT / "data" / "records.json"
    if not rec_path.exists():
        print("data/records.json is missing. Run scripts/build_records.py first.", file=sys.stderr)
        return 2
    records = json.loads(rec_path.read_text(encoding="utf-8"))
    questions = load_questions(EVAL_DIR / "queries.csv")
    for q in questions:
        q["lang_file"], q["source"], q["state"] = None, "evaluation/queries.csv", q["state"] or "AP"
    calib = load_questions(EVAL_DIR / "calibration.csv")
    lang_qs, missing, broken = load_language_files()
    for code in missing:
        print(f"missing language file: evaluation/languages/{code}.csv ({LANG_NAMES[code]})")
    for b in broken:
        print(f"broken language file: {b['file']}: " + " | ".join(b["problems"]))
    if limit is not None:
        questions, lang_qs = questions[:limit], lang_qs[:limit]
    known = {r["id"] for r in records}
    changes = prune_expected(questions, known) + prune_expected(lang_qs, known)
    for line in changes:
        print("scoring change:", line)
    for line in title_copies(questions + lang_qs + calib, records):
        print("warning:", line)

    search = get_search()
    try:
        from careroute.param2 import describe
        model_info = describe()
    except Exception as exc:  # describe() never returns the key
        model_info = {"error": f"{type(exc).__name__}"}
    thr_path = ROOT / "data" / "threshold.json"
    threshold = json.loads(thr_path.read_text(encoding="utf-8")) if thr_path.exists() else None
    if threshold is None:
        print("warning: data/threshold.json is missing, so the app runs with no cutoff. Run calibrate.py first.")

    bm_en = Baseline("bm25_en", records, english_text)
    bm_all = Baseline("bm25_all", records, all_language_text)
    for b in (bm_en, bm_all):
        b.calibrate(calib)

    allq = questions + lang_qs
    leaked = not_held_out(allq)
    for q in allq:
        q["not_held_out"] = leaked.get(q["query_id"])
    for qid, why in leaked.items():
        print(f"not held out, left out of every score: {qid}: {why}")
    items = [{"text": q["query_text"], "state": q["state"], "group": q["lang_file"] or "main"} for q in allq]
    started = time.perf_counter()

    def on_done(group, pairs):
        save_group(group, [make_row(allq[i], o, (bm_en, bm_all)) for i, o in pairs], out_dir / "runs")
        n_err = sum("error" in o for _, o in pairs)
        print(f"saved runs/{group}.json: {len(pairs)} questions, {n_err} not answered")

    outcomes = run_many(search, items, on_group_done=on_done)
    wall = time.perf_counter() - started
    rows = [make_row(q, o, (bm_en, bm_all)) for q, o in zip(allq, outcomes)]
    main_rows, lang_rows = rows[:len(questions)], rows[len(questions):]
    errors = [{"query_id": r["query_id"], "language": r["query_language"], "source": r["source"], "error": r["error"]}
              for r in rows if r.get("error")]
    answered = [r for r in rows if not r.get("error")]
    if not answered:
        print("FAILED: the live model did not answer any question. Nothing is scored.", file=sys.stderr)
        for e in errors[:5]:
            print(f"  {e['query_id']}: {e['error']}", file=sys.stderr)
        return 2
    for e in errors:
        print(f"NOT ANSWERED {e['query_id']}: {e['error']}", file=sys.stderr)

    main_ok = system_view(main_rows, "careroute")
    systems = {
        "careroute": summarise_by_language(main_ok, "returned_ids"),
        "careroute_ranking_only": summarise_by_language(main_ok, "ranked_ids"),
        "bm25_en": summarise_by_language(system_view(main_rows, "bm25_en"), "returned_ids"),
        "bm25_all": summarise_by_language(system_view(main_rows, "bm25_all"), "returned_ids"),
    }

    failures = []
    for r in answered:
        if r.get("not_held_out"):
            continue  # not scored, listed under "Not held out"
        if r["query_scope"] == "in" and r["expected"] and not top1(r["returned_ids"], r["expected"]):
            kind = "turned away" if r["turned_away"] else "first result not expected"
            failures.append({"query_id": r["query_id"], "language": r["query_language"], "kind": kind,
                             "question": r["query_text"], "expected": r["expected"], "got": r["ranked_ids"][:3],
                             "scores": r["ranked_scores"][:3], "reason": ""})
        if r["query_scope"] == "out" and not r["turned_away"]:
            failures.append({"query_id": r["query_id"], "language": r["query_language"], "kind": "out of scope not turned away",
                             "question": r["query_text"], "expected": [], "got": r["ranked_ids"][:3],
                             "scores": r["ranked_scores"][:3], "reason": ""})

    ms = [r["ms"] for r in answered]
    main_groups = group_order(main_rows)
    results = {
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "generated_at_ist": now_ist(),
        "model": model_info,
        "model_name": model_info.get("model"),
        "test_size": {"total": len(main_rows), "in_scope": sum(r["query_scope"] == "in" for r in main_rows),
                      "out_of_scope": sum(r["query_scope"] == "out" for r in main_rows),
                      "by_language": {g: sum(language_group(r["query_language"]) == g for r in main_rows) for g in main_groups},
                      "states": sorted({r["state"] for r in main_rows}),
                      "language_set": len(lang_rows), "language_files": len({r["lang_file"] for r in lang_rows}),
                      "all_questions": len(rows), "answered_live": len(answered), "not_answered": len(errors)},
        "records_in_index": len(records),
        "threshold": threshold,
        "scoring_settings": scoring_settings(),
        "scoring_changes": changes,
        "seen_in_tuning": [f"{qid}: {why}" for qid, why in leaked.items()],
        "not_held_out": [{"query_id": qid, "reason": why} for qid, why in leaked.items()],
        "systems": systems,
        "languages": {"rows": language_table(lang_rows), "overall": three_systems(lang_rows),
                      "missing": [{"code": c, "name": LANG_NAMES[c]} for c in missing], "broken": broken},
        "totals": {"questions": len(rows), "answered_live": len(answered), "not_answered": len(errors),
                   **three_systems(rows)},
        "languages_tested": sorted({base_lang(r["query_language"]) for r in answered}),
        "timing": dict(timing_summary(ms), workers=WORKERS, wall_seconds=round(wall, 1)),
        "errors": errors,
        "failures": len(failures),
    }
    (out_dir / "results.json").write_text(json.dumps(results, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    with open(out_dir / "results.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["query_id", "source", "query_language", "query_scope", "state", "expected_ids", "match", "cutoff",
                    "returned_ids", "ranked_ids", "ranked_scores", "top1", "hit_at_3", "recall_at_5", "turned_away", "ms",
                    "bm25_en_ids", "bm25_en_turned_away", "bm25_all_ids", "bm25_all_turned_away", "need", "error"])
        for r in rows:
            scored = bool(r["expected"]) and not r.get("error")
            w.writerow([r["query_id"], r["source"], r["query_language"], r["query_scope"], r["state"], ";".join(r["expected"]),
                        r["match"], r["cutoff"], ";".join(r["returned_ids"]), ";".join(r["ranked_ids"]),
                        ";".join(str(s) for s in r["ranked_scores"]),
                        top1(r["returned_ids"], r["expected"]) if scored else "",
                        hit_at(r["returned_ids"], r["expected"], 3) if scored else "",
                        round(recall_at(r["returned_ids"], r["expected"], 5), 4) if scored else "",
                        "" if r.get("error") else r["turned_away"], r["ms"], ";".join(r["bm25_en"]["returned_ids"]),
                        r["bm25_en"]["turned_away"], ";".join(r["bm25_all"]["returned_ids"]), r["bm25_all"]["turned_away"],
                        r["need"], r.get("error") or ""])

    (out_dir / "evaluation.md").write_text(render_md(results, failures), encoding="utf-8")
    print(f"wrote results.csv, results.json, evaluation.md: {len(answered)} of {len(rows)} questions answered live, "
          f"{len(failures)} failures, {wall:.0f} s")
    return 0


def metrics_table(by_lang: dict) -> list[str]:
    groups = list(by_lang)  # "all" first, then the language groups in order
    lines = ["| Measure | " + " | ".join(group_label(g) for g in groups) + " |", "|---" * (1 + len(groups)) + "|"]
    for key, label in METRIC_LABELS:
        lines.append(f"| {label} | " + " | ".join(pct(by_lang[g][key]) for g in groups) + " |")
    lines.append("| Questions scored for relevance | " + " | ".join(str(by_lang[g]["n_scored"]) for g in groups) + " |")
    return lines


SYSTEM_LABELS = [("careroute", "CareRoute (Param 2)"), ("bm25_en", "BM25, English text"),
                 ("bm25_all", "BM25, every language in the records")]


def compare_table(systems: dict, key_all: bool = True) -> list[str]:
    lines = ["| Measure | " + " | ".join(n for _, n in SYSTEM_LABELS) + " |", "|---|---|---|---|"]
    for key, label in METRIC_LABELS:
        lines.append(f"| {label} | " + " | ".join(
            pct((systems[s]["all"] if key_all else systems[s])[key]) for s, _ in SYSTEM_LABELS) + " |")
    return lines


def language_rows_table(lang: dict) -> list[str]:
    """Counts, not percentages: there are only six questions per language."""
    lines = ["| Language | Right record first | In the first three | Off-topic question turned away | Kept fully separate: right record first |",
             "|---|---|---|---|---|"]
    total = dict.fromkeys(("all", "all_first", "all_top3", "separate", "separate_first", "off_topic", "off_topic_turned_away"), 0)
    for r in lang["rows"]:
        c = r["counts"]
        for k in total:
            total[k] += c[k]
        lines.append(f"| {r['name']} | {c['all_first']} of {c['all']} | {c['all_top3']} of {c['all']} | "
                     f"{c['off_topic_turned_away']} of {c['off_topic']} | {c['separate_first']} of {c['separate']} |")
    t = total
    lines.append(f"| **All** | **{t['all_first']} of {t['all']}** | **{t['all_top3']} of {t['all']}** | "
                 f"**{t['off_topic_turned_away']} of {t['off_topic']}** | **{t['separate_first']} of {t['separate']}** |")
    return lines + ["", LANGUAGE_NOTE]


def how_scoring_works(st: dict) -> list[str]:
    if not st:
        return ["The scoring settings could not be read from careroute/search.py.", ""]
    return [
        f"Each record gets a score from two comparisons: the question against the record, and the question against "
        f"a short description of each need. The need part counts {st.get('need_weight')} as much as the record part.",
        "",
        f"Records tagged with the main need of the question get a small lift of {st.get('main_need_bonus')} on top of "
        "their score. This puts the records for the illness or need someone named ahead of general funds.",
        "",
        f"When the closest need is a general one (such as money), the closest specific need within "
        f"{st.get('general_margin')} of it is used instead, so a question about paying for dialysis is read as a "
        "dialysis question." + (f" If a need of the best record is within {st.get('tie_margin')} of the chosen need, "
        "that need is used." if st.get("tie_margin") is not None else ""),
        "",
        f"A long question is also split into sentences, up to {st.get('max_sentences')} of them. Each sentence is "
        "compared with the needs on its own and the closest one counts, so the sentence that names the illness is "
        "not drowned out by sentences about money or travel. Records are still compared with the whole question.",
        "",
        "These settings were chosen on the questions in evaluation/practice.csv only. No test or calibration "
        "question was used to choose them. Test questions that repeat or closely paraphrase a practice or example "
        "question are left out of every score; they are listed under Not held out.",
        ""]


def render_md(res: dict, failures: list[dict]) -> str:
    ts = res["test_size"]
    lang = res.get("languages") or {}
    out = ["# CareRoute evaluation", "",
           f"Generated by `evaluation/run_eval.py` on {res['generated_at_ist']}. Every number below comes from that run. "
           f"Model: {res.get('model_name') or 'unknown'}.", "",
           "## Test size", "",
           f"{ts['all_questions']} questions in all, {ts['answered_live']} answered by the live model, "
           f"{ts['not_answered']} not answered.", "",
           f"Main test, `evaluation/queries.csv`: {ts['total']} questions, {ts['in_scope']} in scope, "
           f"{ts['out_of_scope']} out of scope. By language, out of scope included: "
           + ", ".join(f"{group_label(g)} {n}" for g, n in ts["by_language"].items()) + ". "
           f"States used: {', '.join(ts['states'])}.", "",
           f"Language set, `evaluation/languages/*.csv`: {ts['language_set']} questions from {ts['language_files']} "
           "files, asked for All of India (state IN).", "",
           f"{res['records_in_index']} records in the index.", "",
           "## How the score works", "", *how_scoring_works(res.get("scoring_settings") or {}),
           "## Main test by language", "", *metrics_table(res["systems"]["careroute"]), "",
           "## Main test, ranking only (ignores the cutoff)", "", *metrics_table(res["systems"]["careroute_ranking_only"]), "",
           "## Main test against keyword search", "", *compare_table(res["systems"]), ""]
    if lang.get("rows"):
        out += ["## All-India language set, one row per language", "", *language_rows_table(lang), "",
                "## Language set against keyword search", "", *compare_table(lang["overall"], key_all=False), ""]
    out += ["## Missing or broken language files", ""]
    if lang.get("missing"):
        out.append("Missing: " + ", ".join(f"{m['name']} (evaluation/languages/{m['code']}.csv)" for m in lang["missing"]) + ".")
    for b in lang.get("broken") or []:
        out.append(f"- Broken: {b['file']}: " + "; ".join(b["problems"]))
    if not lang.get("missing") and not lang.get("broken"):
        out.append("None.")
    out += ["", "## Every question, all sets, against keyword search", "", *compare_table(res["totals"], key_all=False), "",
            "## Time per question", "",
            f"Median {res['timing']['median_ms']} ms, slowest {res['timing']['slowest_ms']} ms, over {res['timing']['n']} "
            f"questions. {res['timing']['workers']} questions ran at the same time, and the whole run took "
            f"{res['timing']['wall_seconds']} s.", "",
            "## Cutoff", "", f"`data/threshold.json`: {json.dumps(res['threshold'] and {k: res['threshold'].get(k) for k in ('default', 'by_script')}, ensure_ascii=False)}", ""]
    if res.get("errors"):
        out += ["## Not answered by the model", "", f"{len(res['errors'])} questions got no live answer after the retries. "
                "They are left out of every score, for CareRoute and for keyword search alike.", "",
                *[f"- {e['query_id']} ({e['language']}, {e['source']}): {e['error']}" for e in res["errors"]], ""]
    if res.get("seen_in_tuning"):
        out += ["## Not held out", "", f"{len(res['seen_in_tuning'])} test questions repeat or closely paraphrase a question in "
                "`evaluation/practice.csv` or `data/examples.json`, which were used to choose the scoring settings. "
                "They are left out of every score, for CareRoute and for keyword search alike, and should be replaced:", "",
                *[f"- {x}" for x in res["seen_in_tuning"]], ""]
    if res["scoring_changes"]:
        out += ["## Scoring changes", "", *[f"- {c}" for c in res["scoring_changes"]], ""]
    out += ["## Every failure", "", f"{len(failures)} failures. The reason column is for a person to fill in.", "",
            "| Id | Language | Kind | Question | Expected | Got (top 3) | Scores | Reason |", "|---|---|---|---|---|---|---|---|"]
    for f in failures:
        q = f["question"].replace("|", "/")
        out.append(f"| {f['query_id']} | {f['language']} | {f['kind']} | {q} | {', '.join(f['expected']) or 'none'} | "
                   f"{', '.join(f['got']) or 'none'} | {', '.join(str(s) for s in f['scores'])} | {f['reason']} |")
    out += ["", "## Limits", "",
            f"- {ts['all_questions']} questions is a small test. In a language with 6 questions, one question moves "
            "that language's score by about 17 points.",
            "- The questions and expected ids were written before any system output existed. Most languages have one "
            "writer, and nobody checked the wording with a native speaker today.",
            "- The demo question, the example questions in data/examples.json and the questions in evaluation/practice.csv "
            "were used to choose the scoring settings. None of them, and no close copy, is in the test or calibration files.",
            "- Recall at 5 cannot reach 1 for a question with more than 5 expected records.",
            "- Ranking-only numbers use what search() returns: up to 5 results above the cutoff, or the 3 nearest when it "
            "turns a question away.",
            "- Only the English record text is embedded, so every other language is a cross-language match.",
            "- Times were measured with several questions running at once, so one question alone may be faster.",
            "- Scores show how well the right records are found. They say nothing about whether a family qualifies.", ""]
    return "\n".join(out)


if __name__ == "__main__":
    raise SystemExit(main())
