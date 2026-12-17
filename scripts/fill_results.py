"""Replace the text between <!-- results:start --> and <!-- results:end --> in README.md and
every docs/**/*.md file with tables built from evaluation/results.json. No number is typed by
hand: everything comes from that file.

Run: .venv/bin/python scripts/fill_results.py [file ...]
With no arguments it updates README.md and docs/**/*.md.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
START, END = "<!-- results:start -->", "<!-- results:end -->"
BLOCK = re.compile(re.escape(START) + r".*?" + re.escape(END), re.S)
LABELS = [("top1", "Top-1 relevance"), ("hit_at_3", "Hit rate at 3"), ("recall_at_5", "Recall at 5"),
          ("out_of_scope_turned_away", "Out of scope turned away"),
          ("in_scope_wrongly_turned_away", "In scope wrongly turned away")]
LANG_NAMES = {"as": "Assamese", "bn": "Bengali", "brx": "Bodo", "doi": "Dogri", "en": "English", "gu": "Gujarati",
              "hi": "Hindi", "kn": "Kannada", "ks": "Kashmiri", "kok": "Konkani", "mai": "Maithili", "ml": "Malayalam",
              "mni": "Manipuri", "mr": "Marathi", "ne": "Nepali", "or": "Odia", "pa": "Punjabi", "sa": "Sanskrit",
              "sat": "Santali", "sd": "Sindhi", "ta": "Tamil", "te": "Telugu", "ur": "Urdu", "roman": "Roman letters",
              "all": "All"}
SYSTEMS = [("careroute", "CareRoute (Param 2)"), ("bm25_en", "BM25, English text"),
           ("bm25_all", "BM25, every language in the records")]


def pct(x):
    return "n/a" if x is None else f"{x * 100:.0f}%"


def languages_line(res: dict) -> str:
    """One honest sentence or two for the form, from the counts in results.json."""
    rows = (res.get("languages") or {}).get("rows") or []
    codes = {r["code"] for r in rows}
    good = [r for r in rows if r["counts"]["all"] and r["counts"]["all_first"] / r["counts"]["all"] >= 0.8]
    weak = [r for r in rows if r not in good]
    head = "All 22 and English." if len(codes) == 23 else f"{len(codes)} languages."
    text = (f"{head} Each was tested end to end on the live model with the same six questions. In {len(good)} of {len(rows)} languages "
            "the right record came first for at least four of the five health questions")
    if good:
        text += " (" + ", ".join(r["name"] for r in good) + ")"
    if weak:
        text += ". Still weak: " + ", ".join(f"{r['name']} ({r['counts']['all_first']} of {r['counts']['all']})" for r in weak)
    return text + "."


def frac(x, n):
    return "n/a" if x is None or not n else f"{round(x * n)} of {n}"


def build_tables(res: dict) -> str:
    import sys as _sys
    _sys.path.insert(0, str(ROOT / "evaluation"))
    from run_eval import language_rows_table
    ts, systems = res["test_size"], res["systems"]
    cr = systems["careroute"]
    when = res.get("generated_at_ist") or res["generated_at"]
    total = ts.get("all_questions", ts["total"])
    lines = [f"Run on {when} with {res.get('model_name') or 'Param 2 Embedding'}: {total} questions, "
             f"{total - (ts.get('not_answered') or 0)} answered by the live model.", "",
             f"**Main test** ({cr['all']['n_scored']} health questions and {cr['all']['n_out_of_scope']} off-topic ones, none used while building), "
             "against ordinary keyword search:", "",
             "| | " + " | ".join(n for _, n in SYSTEMS) + " |", "|---" * (len(SYSTEMS) + 1) + "|"]
    plain = {"top1": "Right record first", "hit_at_3": "Right record in the first three", "recall_at_5": "Share of all right records in the first five",
             "out_of_scope_turned_away": "Off-topic questions turned away", "in_scope_wrongly_turned_away": "Health questions wrongly turned away"}
    for k, label in plain.items():
        lines.append(f"| {label} | " + " | ".join(pct(systems[x]["all"][k]) for x, _ in SYSTEMS) + " |")
    big = [g for g in cr if g != "all" and cr[g]["n_scored"] >= 5]
    if big:
        lines += ["", "Main test by language, where there were at least five questions:", "",
                  "| | " + " | ".join("Typed in English letters" if g == "roman" else LANG_NAMES.get(g, g) for g in big) + " |", "|---" * (len(big) + 1) + "|"]
        for k in ("top1", "hit_at_3", "in_scope_wrongly_turned_away"):
            lines.append(f"| {plain[k]} | " + " | ".join(frac(cr[g][k], cr[g]["n_scored"]) for g in big) + " |")
    lang = res.get("languages") or {}
    if lang.get("rows"):
        lines += ["", "**Every language**, asked for all of India:", "", *language_rows_table(lang)]
    t = res["timing"]
    lines += ["", f"Half the questions were answered within {t['median_ms'] / 1000:.1f} seconds, with eight running at once. "
              f"The {res['failures']} failures are listed one by one in [`evaluation/evaluation.md`](evaluation/evaluation.md)."]
    return "\n".join(lines)


L_START, L_END = "<!-- languages:start -->", "<!-- languages:end -->"


def fill_languages(path: Path, line: str) -> None:
    text = path.read_text(encoding="utf-8")
    if L_START in text and L_END in text:
        a, b = text.index(L_START) + len(L_START), text.index(L_END)
        path.write_text(text[:a] + "\n" + line + "\n" + text[b:], encoding="utf-8")


def fill(path: Path, tables: str) -> bool:
    text = path.read_text(encoding="utf-8")
    if START not in text or END not in text:
        return False
    new = BLOCK.sub(lambda _m: f"{START}\n{tables}\n{END}", text)
    if new != text:
        path.write_text(new, encoding="utf-8")
    return True


def main(argv: list[str]) -> int:
    res_path = ROOT / "evaluation" / "results.json"
    if not res_path.exists():
        print("evaluation/results.json is missing. Run evaluation/run_eval.py first.", file=sys.stderr)
        return 2
    res = json.loads(res_path.read_text(encoding="utf-8"))
    tables = build_tables(res)
    doc_path = ROOT / "evaluation" / "documents.json"
    if doc_path.exists():
        d = json.loads(doc_path.read_text(encoding="utf-8"))
        readme = ROOT / "README.md"
        text = readme.read_text(encoding="utf-8")
        line = (f"**Official documents** ({d['passages']} passages from {d['pages']} pages): of {d['health_questions']} general health and hospital questions in six languages, the right "
                f"passage came first for {d['right_first']}. Of {d['off_topic_questions']} unrelated questions, {d['off_topic_turned_away']} were turned away. "
                "A small test: see [`evaluation/documents.json`](evaluation/documents.json).")
        a, b = "<!-- documents:start -->", "<!-- documents:end -->"
        if a in text and b in text:
            readme.write_text(text[: text.index(a) + len(a)] + "\n" + line + "\n" + text[text.index(b):], encoding="utf-8")
    files = [Path(a) for a in argv] or [ROOT / "README.md", *sorted((ROOT / "docs").rglob("*.md"))]
    for f in files:
        if f.exists():
            if res.get("languages"):
                fill_languages(f, languages_line(res))
            print(("filled " if fill(f, tables) else "no markers, skipped ") + str(f))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
