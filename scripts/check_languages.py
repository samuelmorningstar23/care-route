"""Compare every language with the English: nothing missing, no changed number, right script.

  .venv/bin/python scripts/check_languages.py

Ordinary code. It cannot judge whether a translation reads well. A person has to do that.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src" / "backend"))

from careroute.records import LANGUAGES, LIST_FIELDS, TEXT_FIELDS  # noqa: E402
from careroute.search import detect_script  # noqa: E402

SCRIPT = {"as": "bengali", "bn": "bengali", "gu": "gujarati", "kn": "kannada", "ks": "arabic", "ml": "malayalam", "mni": "meetei",
          "or": "odia", "pa": "gurmukhi", "sat": "olchiki", "ta": "tamil", "te": "telugu", "ur": "arabic"}
LOCAL_DIGITS = {ord(c): str(i % 10) for start in (0x0966, 0x09E6, 0x0A66, 0x0AE6, 0x0B66, 0x0BE6, 0x0C66, 0x0CE6, 0x0D66, 0x06F0, 0x0660, 0x1C50, 0xABF0)
                for i, c in enumerate(chr(start + k) for k in range(10))}


def numbers(text: str) -> list[str]:
    plain = text.translate(LOCAL_DIGITS)
    return sorted(re.sub(r"[,\s-]", "", n) for n in re.findall(r"\d[\d,\-]*(?:\.\d+)?", plain))


def holes(text: str) -> set[str]:
    return set(re.findall(r"\{[a-z]+\}", text))


def main() -> int:
    records = [r for r in json.loads((ROOT / "data/records.json").read_text(encoding="utf-8"))]
    india = [r for r in records if r["state"] == "IN"]
    english = json.loads((ROOT / "src/frontend/src/i18n/en.json").read_text(encoding="utf-8"))
    needs = [n["id"] for n in json.loads((ROOT / "data/needs.json").read_text(encoding="utf-8"))]
    states = ["IN"] + [s["id"] for s in json.loads((ROOT / "data/states.json").read_text(encoding="utf-8"))]
    total = 0
    for code, name, _ in LANGUAGES:
        if code == "en":
            continue
        want, bad = SCRIPT.get(code, "devanagari"), []
        page = ROOT / f"src/frontend/src/i18n/{code}.json"
        if not page.is_file():
            print(f"{code:4} {name}: no interface file"); total += 1
            continue
        ui = json.loads(page.read_text(encoding="utf-8"))
        bad += [f"interface: missing {k}" for k in english if not str(ui.get(k, "")).strip()]
        bad += [f"interface: {k} placeholders differ" for k in english if k in ui and holes(english[k]) != holes(ui[k])]
        bad += [f"interface: {k} numbers {numbers(english[k])} became {numbers(ui[k])}" for k in english if k in ui and numbers(english[k]) != numbers(ui[k])]
        if code not in ("te", "hi"):
            path = ROOT / f"data/lang/{code}.json"
            lang = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
            bad += [f"needs: missing {n}" for n in needs if not str((lang.get("needs") or {}).get(n, "")).strip()]
            bad += [f"states: missing {s}" for s in states if not str((lang.get("states") or {}).get(s, "")).strip()]
            if lang.get("hold_back_records"):
                total += len(bad)
                print(f"{code:4} {name}: page ok, record text held back" if not bad else f"{code:4} {name}: {bad[:6]}")
                continue
            texts = {r["id"]: (lang.get("records") or {}).get(r["id"]) or {} for r in india}
        else:
            texts = {r["id"]: {f: (r.get(f) or {}).get(code) for f in TEXT_FIELDS + LIST_FIELDS} for r in india}
        for r in india:
            t = texts[r["id"]]
            for f in TEXT_FIELDS:
                en, tr = (r[f].get("en") or "").strip(), str(t.get(f) or "").strip()
                if en and not tr:
                    bad.append(f"{r['id']} {f}: missing")
                elif en and numbers(en) != numbers(tr):
                    bad.append(f"{r['id']} {f}: numbers {numbers(en)} became {numbers(tr)}")
                elif len(en) > 25 and detect_script(tr) != want:
                    bad.append(f"{r['id']} {f}: not in the expected script")
            for f in LIST_FIELDS:
                en, tr = r[f].get("en") or [], t.get(f) or []
                if len(en) != len(tr):
                    bad.append(f"{r['id']} {f}: {len(en)} items in English, {len(tr)} here")
                elif numbers(" ".join(en)) != numbers(" ".join(tr)):
                    bad.append(f"{r['id']} {f}: numbers differ")
        total += len(bad)
        print(f"{code:4} {name}: {'ok' if not bad else str(len(bad)) + ' to look at'}")
        for b in bad[:12]:
            print("       ", b)
    print(f"\n{total} differences. Some are harmless, such as a number written as a word. Read each one.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
