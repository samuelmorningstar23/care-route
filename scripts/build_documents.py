"""Make the document search: download official pages, cut them into passages, embed them with Param 2.

  .venv/bin/python scripts/build_documents.py

Reads data/documents/*.csv (url, title, publisher, kind) and the source page of every record. Writes
data/documents/passages.json and data/doc_vectors.npz. Passages are the page's own words, never rewritten.
Passages that give doses of medicine are left out: CareRoute does not give medical advice.
"""
from __future__ import annotations

import csv
import hashlib
import io
import json
import logging
import re
import sys
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlparse

import httpx
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src" / "backend"))

from careroute import param2  # noqa: E402

DOCS = ROOT / "data" / "documents"
OFFICIAL = (".gov.in", ".nic.in", ".ac.in", ".edu.in", ".res.in")
BLOCK = {"p", "li", "td", "th", "div", "section", "article", "h1", "h2", "h3", "h4", "h5", "h6", "br", "tr", "dd", "dt", "blockquote"}
SKIP = {"script", "style", "nav", "header", "footer", "form", "select", "option", "button", "noscript", "svg"}
DOSE = re.compile(r"\b\d+(?:\.\d+)?\s?(?:mg|mcg|µg|iu|ml/kg|mg/kg|gm?/kg)\b|\b(?:once|twice|thrice) (?:a day|daily)\b|\btab(?:let)?s?\.? (?:of )?\w+ \d", re.I)
NOISE = re.compile(r"minutes of the meeting|acts, rules|:: national|government of tamil nadu$|cookie|copyright|all rights reserved|last updated|visitor|screen reader|skip to|javascript|sitemap|tender|recruitment|click here|log ?in|password|captcha", re.I)
MIN_WORDS, TARGET, MAX_PER_PAGE, LIMIT = 22, 95, 26, 1500


class Text(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self.skip = 0

    def handle_starttag(self, tag, attrs):
        if tag in SKIP:
            self.skip += 1
        elif tag in BLOCK:
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in SKIP:
            self.skip = max(0, self.skip - 1)
        elif tag in BLOCK:
            self.parts.append("\n")

    def handle_data(self, data):
        if not self.skip:
            self.parts.append(data)


def read(url: str) -> str:
    """The page as last read. Tries three times, and keeps a local copy in var/ so a slow site does not remove content."""
    copy = ROOT / "var" / "documents" / (hashlib.sha1(url.encode()).hexdigest() + ".txt")
    for wait in (0, 2, 5):
        time.sleep(wait)
        text = download(url)
        if len(text.split()) >= MIN_WORDS:
            copy.parent.mkdir(parents=True, exist_ok=True)
            copy.write_text(text, encoding="utf-8")
            return text
    return copy.read_text(encoding="utf-8") if copy.is_file() else ""


def download(url: str) -> str:
    """Page text, or an empty string when the site refuses or the page is not readable. No workarounds."""
    try:
        r = httpx.get(url, timeout=25, follow_redirects=True)
        if r.status_code != 200 or len(r.content) > 6_000_000:
            return ""
        if r.content[:5] == b"%PDF-":
            from pypdf import PdfReader
            logging.getLogger("pypdf").setLevel(logging.ERROR)
            pages = [(p.extract_text() or "") for p in PdfReader(io.BytesIO(r.content)).pages[:30]]
            # A PDF breaks lines in the middle of sentences, so join them. Blank lines still separate blocks.
            return "\n\n".join(re.sub(r"(?<!\n)\n(?!\n)", " ", re.sub(r"\n\s+\n", "\n\n", p)) for p in pages)
        parser = Text()
        parser.feed(r.text)
        return "".join(parser.parts)
    except Exception:
        return ""


def menu_line(b: str) -> bool:
    """Website menu entries: short, no sentence mark, and nearly every word starts with a capital."""
    words = [w for w in re.findall(r"[A-Za-z][\w'-]*", b) if len(w) > 2]
    return len(b.split()) < 13 and not re.search(r"[.?!:;,]", b) and len(words) > 1 and sum(w[0].isupper() for w in words) >= 0.7 * len(words)


def passages(text: str, common: set[str]) -> list[str]:
    """Cut a page into pieces of about a hundred words. Blocks stay on their own lines. No word or mark is added."""
    blocks = [re.sub(r"\s+", " ", x).strip(" \u2022\uf0b7") for x in text.split("\n")]
    blocks = [b for b in blocks if len(b.split()) >= 4 and b not in common and not NOISE.search(b) and not menu_line(b)]
    units: list[str] = []
    for b in blocks:  # a long block is cut at sentence ends
        piece: list[str] = []
        for sentence in re.split(r"(?<=[.?!।])\s+(?=[A-Z\u0900-\u0D7F])", b):
            piece.append(sentence)
            if len(" ".join(piece).split()) >= TARGET:
                units.append(" ".join(piece)); piece = []
        if piece:
            units.append(" ".join(piece))
    out, cur = [], []
    for u in units:
        if cur and len(" ".join(cur + [u]).split()) > TARGET * 1.5:
            out.append("\n".join(cur)); cur = []
        cur.append(u)
        if len(" ".join(cur).split()) >= TARGET:
            out.append("\n".join(cur)); cur = []
    if cur:
        out.append("\n".join(cur))
    keep = [p for p in out if MIN_WORDS <= len(p.split()) <= 200 and not DOSE.search(p) and sum(c.isdigit() for c in p) < len(p) * 0.12
            and sum(w.isupper() and len(w) > 3 for w in p.split()) < len(p.split()) * 0.35]
    return list(dict.fromkeys(keep))[:MAX_PER_PAGE]


def main() -> int:
    pages: dict[str, dict] = {}
    for f in sorted(DOCS.glob("*.csv")):
        for row in csv.DictReader(f.open(encoding="utf-8")):
            if row.get("url") and urlparse(row["url"]).netloc.endswith(OFFICIAL):
                pages.setdefault(row["url"].strip(), {"title": row["title"].strip(), "publisher": row["publisher"].strip(), "kind": row.get("kind", "health")})
    for r in json.loads((ROOT / "data" / "records.json").read_text(encoding="utf-8")):
        s = r.get("source") or {}
        if s.get("url") and urlparse(s["url"]).netloc.endswith(OFFICIAL):
            pages.setdefault(s["url"], {"title": r["title"]["en"], "publisher": s["name"], "kind": "scheme", "state": r["state"]})
    with ThreadPoolExecutor(10) as pool:
        texts = dict(zip(pages, pool.map(read, pages)))
    seen = Counter(x for t in texts.values() for x in {re.sub(r"\s+", " ", y).strip() for y in t.split("\n")} if len(x) > 20)
    common = {x for x, n in seen.items() if n >= 4}  # menus and footers repeat across pages
    out, taken = [], set()
    for url, info in pages.items():
        for i, p in enumerate(passages(texts[url], common)):
            if p not in taken:
                taken.add(p); out.append({"id": f"doc-{len(out) + 1}", "text": p, "url": url, **info})
    out = out[:LIMIT]
    used = {p["url"] for p in out}
    print(f"{len(out)} passages from {len(used)} of {len(pages)} official pages. Not readable today: {len(pages) - len(used)}.")
    if not out:
        return 1
    groups = [out[i:i + 32] for i in range(0, len(out), 32)]
    with ThreadPoolExecutor(6) as pool:
        vectors = np.vstack(list(pool.map(lambda g: param2.embed_documents([f"{p['title']}. {p['text']}" for p in g]), groups)))
    (DOCS / "passages.json").write_text(json.dumps({"opened_on": date.today().isoformat(), "passages": out}, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    np.savez_compressed(ROOT / "data" / "doc_vectors.npz", ids=np.array([p["id"] for p in out]), vectors=vectors.astype(np.float16))
    print(f"Saved {len(out)} passages and their vectors. By kind: {dict(Counter(p['kind'] for p in out))}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
