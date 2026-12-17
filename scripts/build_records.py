"""Merge the lane files into data/records.json.

  .venv/bin/python scripts/build_records.py [--allow-partial] [--data-dir PATH]

Fails loudly with a readable list of problems. A related_id that points to a record that
does not exist is removed with a printed warning, because planned records may be dropped.
--allow-partial lets missing or empty lane files through while the lanes are still working.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src" / "backend"))

from careroute import config  # noqa: E402
from careroute.records import (  # noqa: E402
    ALL_INDIA,
    LANGS,
    LIST_FIELDS,
    TEXT_FIELDS,
    content_text,
    district_names,
    lane_files,
    load_needs,
    load_states,
    read_json,
    validate_record,
)


def add_languages(records: list[dict], data_dir: Path, warnings: list[str]) -> None:
    """Copy data/lang/<code>.json into the India-wide records. English stays the reference."""
    for path in sorted((data_dir / "lang").glob("*.json")):
        code = path.stem
        try:
            data = read_json(path)
            texts = data.get("records") or {}
        except (OSError, ValueError, AttributeError) as exc:
            warnings.append(f"lang/{path.name}: skipped, not valid ({exc})")
            continue
        if code not in LANGS:
            warnings.append(f"lang/{path.name}: skipped, unknown language code")
            continue
        if data.get("hold_back_records"):
            warnings.append(f"lang/{path.name}: record text held back: {data['hold_back_records']}")
            continue
        missing = []
        for rec in records:
            if rec.get("state") != ALL_INDIA:
                continue
            t = texts.get(rec["id"])
            if not isinstance(t, dict) or not str(t.get("title") or "").strip():
                missing.append(rec["id"])
                continue
            for field in TEXT_FIELDS:
                if isinstance(t.get(field), str):
                    rec[field] = {**(rec.get(field) or {}), code: t[field].strip()}
            for field in LIST_FIELDS:
                english = (rec.get(field) or {}).get("en") or []
                value = t.get(field)
                if isinstance(value, list) and len(value) == len(english) and all(isinstance(x, str) for x in value):
                    rec[field] = {**(rec.get(field) or {}), code: value}
                elif english:
                    warnings.append(f"lang/{path.name}: {rec['id']} {field} does not match the English list, left out")
            rec["translation_status"] = {**(rec.get("translation_status") or {}), code: "agent_reviewed"}
        if missing:
            warnings.append(f"lang/{path.name}: no text for {', '.join(missing)}")


def build(data_dir: Path, allow_partial: bool = False) -> tuple[list[dict], list[str], list[str]]:
    """Return (records, warnings, problems). records is only meaningful when problems is empty."""
    warnings: list[str] = []
    problems: list[str] = []
    needs = load_needs(data_dir)
    if not needs:
        problems.append("data/needs.json is missing or empty")
    need_ids = {n.get("id") for n in needs}
    states = load_states(data_dir)
    if not states:
        warnings.append("data/states.json is missing, so only records with districts [\"all\"] can pass")
    districts_by_state = district_names(states)

    merged: list[tuple[str, dict]] = []
    for name in lane_files(data_dir):
        path = data_dir / "records" / name
        if not path.is_file():
            (warnings if allow_partial else problems).append(f"{name}: file is missing")
            continue
        try:
            data = read_json(path)
        except (OSError, ValueError) as exc:
            problems.append(f"{name}: not valid JSON ({exc})")
            continue
        if not isinstance(data, list):
            problems.append(f"{name}: must be a JSON array of records")
            continue
        if not data:
            (warnings if allow_partial else problems).append(f"{name}: has no records yet")
        for i, rec in enumerate(data):
            label = f"{name} #{i + 1} ({rec.get('id') if isinstance(rec, dict) else '?'})"
            for p in validate_record(rec, need_ids, districts_by_state):
                problems.append(f"{label}: {p}")
            if isinstance(rec, dict):
                merged.append((name, rec))

    seen: dict[str, str] = {}
    for name, rec in merged:
        rid = rec.get("id")
        if rid in seen:
            problems.append(f"{name}: id {rid!r} is used again (first in {seen[rid]})")
        else:
            seen[rid] = name

    ids = set(seen)
    out = []
    for name, rec in merged:
        rec = dict(rec)
        kept = []
        for rel in rec.get("related_ids") or []:
            if rel == rec.get("id"):
                warnings.append(f"{rec.get('id')}: related_ids points to itself, removed")
            elif rel not in ids:
                warnings.append(f"{rec.get('id')}: related id {rel!r} does not exist, removed")
            elif rel not in kept:
                kept.append(rel)
        rec["related_ids"] = kept
        rec["content_text"] = content_text(rec)
        rec["language"] = "en"
        out.append(rec)
    add_languages(out, data_dir, warnings)
    for rec in out:  # an empty translation is the same as none, so the app can fall back
        for field in TEXT_FIELDS + LIST_FIELDS:
            rec[field] = {k: v for k, v in rec[field].items() if v or k == "en" or not rec[field].get("en")}
    out.sort(key=lambda r: str(r.get("id")))
    if not out and not problems:
        problems.append("no records found in any lane file")
    return out, warnings, problems


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--allow-partial", action="store_true", help="let missing or empty lane files through")
    ap.add_argument("--data-dir", type=Path, default=None, help="defaults to care-route/data")
    args = ap.parse_args(argv)
    data_dir = args.data_dir or config.data_dir()

    records, warnings, problems = build(data_dir, args.allow_partial)
    for w in warnings:
        print(f"warning: {w}")
    if problems:
        print(f"\nbuild_records.py stopped: {len(problems)} problem(s). Nothing was written.\n", file=sys.stderr)
        for p in problems:
            print(f"  - {p}", file=sys.stderr)
        return 1
    target = data_dir / "records.json"
    tmp = target.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(records, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(target)
    by_lane = {}
    for r in records:
        by_lane[r["state"]] = by_lane.get(r["state"], 0) + 1
    print(f"Wrote {len(records)} records to {target} ({', '.join(f'{k}: {v}' for k, v in sorted(by_lane.items()))}).")
    print("Next: .venv/bin/python scripts/build_vectors.py")
    return 0


if __name__ == "__main__":
    sys.exit(main())
