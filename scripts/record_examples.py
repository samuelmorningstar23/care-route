"""Run the example questions through search() and save the real responses.

  .venv/bin/python scripts/record_examples.py

Writes data/recorded_examples.json. The app uses these only when the live model cannot be
reached and the exact example question is asked, and marks them mode "recorded".
Refuses to run unless the live model answered every question.
"""
from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src" / "backend"))

from careroute import config, param2  # noqa: E402
from careroute.records import read_json  # noqa: E402
from careroute.search import SearchError, search  # noqa: E402


def main() -> int:
    path = config.data_dir() / "examples.json"
    if not path.is_file():
        print("data/examples.json is missing.", file=sys.stderr)
        return 1
    examples = read_json(path)
    saved = []
    for ex in examples:
        try:
            resp = search(ex["text"], state=ex.get("state", "AP"), allow_recorded=False)
        except SearchError as exc:
            print(f"Refusing to record: example {ex.get('id')} did not get a live answer ({exc.code}: {exc.message})", file=sys.stderr)
            print("Nothing was written.", file=sys.stderr)
            return 2
        if resp.get("mode") != "live":
            print(f"Refusing to record: example {ex.get('id')} was not answered by the live model.", file=sys.stderr)
            return 2
        now = datetime.now(timezone.utc).isoformat(timespec="seconds")
        saved.append({**ex, "recorded_at": now, "response": resp})
        print(f"  {ex.get('id')} ({ex.get('lang')}): match={resp['match']} top={resp['results'][0]['id'] if resp['results'] else '-'}")
    out = {
        "recorded_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "model": param2.describe(),
        "examples": saved,
    }
    target = config.data_dir() / "recorded_examples.json"
    target.write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Saved {len(saved)} real responses to {target}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
