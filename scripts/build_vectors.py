"""Embed every record's content_text, and describe[0] of every need except "any", with Param 2.
Both are embedded as documents (English only) and saved in data/vectors.npz.

  .venv/bin/python scripts/build_vectors.py [--data-dir PATH]

Saves ids, vectors, a sha256 of each content_text, the model description and the time.
The app compares the hashes with data/records.json and reports vectors_stale.
If the model cannot be reached this stops. It never writes made-up vectors.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src" / "backend"))

from careroute import config, param2  # noqa: E402
from careroute.records import content_text, load_needs, load_records, text_hash  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data-dir", type=Path, default=None)
    args = ap.parse_args(argv)
    data_dir = args.data_dir or config.data_dir()

    records = load_records(data_dir)
    if not records:
        print("data/records.json is missing or empty. Run scripts/build_records.py first.", file=sys.stderr)
        return 1
    ids = [r["id"] for r in records]
    texts = [content_text(r) for r in records]
    needs = [n for n in load_needs(data_dir) if n.get("id") != "any" and n.get("describe")]
    if not needs:
        print("data/needs.json is missing or has no needs with a description.", file=sys.stderr)
        return 1
    need_ids = [n["id"] for n in needs]
    need_texts = [n["describe"][0] for n in needs]
    print(f"Embedding {len(texts)} records and {len(need_texts)} needs with Param 2 ({param2.describe()['mode']} mode)...")
    t0 = time.perf_counter()
    try:
        vectors = param2.embed_documents(texts)
        need_vectors = param2.embed_documents(need_texts)
    except param2.Param2Error as exc:
        print(f"Stopped: {exc.message} (code {exc.code}). No vectors were written.", file=sys.stderr)
        return 2
    took = time.perf_counter() - t0
    target = data_dir / "vectors.npz"
    tmp = data_dir / "vectors.tmp.npz"
    np.savez(
        tmp,
        ids=np.array(ids, dtype=str),
        vectors=vectors.astype(np.float32),
        hashes=np.array([text_hash(t) for t in texts], dtype=str),
        need_ids=np.array(need_ids, dtype=str),
        need_vectors=need_vectors.astype(np.float32),
        need_hashes=np.array([text_hash(t) for t in need_texts], dtype=str),
        model=np.array(json.dumps(param2.describe(), ensure_ascii=False)),
        created_at=np.array(datetime.now(timezone.utc).isoformat(timespec="seconds")),
    )
    tmp.replace(target)
    print(f"Wrote {vectors.shape[0]} record vectors and {need_vectors.shape[0]} need vectors "
          f"of {vectors.shape[1]} values to {target} in {took:.1f}s.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
