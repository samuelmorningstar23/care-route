"""Record format, validation and loading."""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Any

from . import config

STOPS = ["pay", "go", "carry", "call"]
STOP_LABELS = {
    "pay": {"en": "Who can pay", "te": "ఎవరు చెల్లిస్తారు", "hi": "खर्च कौन उठाएगा"},
    "go": {"en": "Where to go", "te": "ఎక్కడికి వెళ్ళాలి", "hi": "कहाँ जाएँ"},
    "carry": {"en": "What to carry", "te": "ఏమి తీసుకెళ్ళాలి", "hi": "क्या साथ ले जाएँ"},
    "call": {"en": "Who to call", "te": "ఎవరికి ఫోన్ చేయాలి", "hi": "किसे फ़ोन करें"},
}
RECORD_TYPES = ["scheme", "coverage", "cash_support", "service", "facility", "documents", "helpline"]
LANGUAGES = [  # code, own name, direction
    ("as", "অসমীয়া", "ltr"), ("bn", "বাংলা", "ltr"), ("brx", "बड़ो", "ltr"), ("doi", "डोगरी", "ltr"), ("en", "English", "ltr"),
    ("gu", "ગુજરાતી", "ltr"), ("hi", "हिन्दी", "ltr"), ("kn", "ಕನ್ನಡ", "ltr"), ("ks", "کٲشُر", "rtl"), ("kok", "कोंकणी", "ltr"),
    ("mai", "मैथिली", "ltr"), ("ml", "മലയാളം", "ltr"), ("mni", "ꯃꯩꯇꯩꯂꯣꯟ", "ltr"), ("mr", "मराठी", "ltr"), ("ne", "नेपाली", "ltr"),
    ("or", "ଓଡ଼ିଆ", "ltr"), ("pa", "ਪੰਜਾਬੀ", "ltr"), ("sa", "संस्कृतम्", "ltr"), ("sat", "ᱥᱟᱱᱛᱟᱲᱤ", "ltr"), ("sd", "सिन्धी", "ltr"),
    ("ta", "தமிழ்", "ltr"), ("te", "తెలుగు", "ltr"), ("ur", "اردو", "rtl"),
]
LANGS = [code for code, _, _ in LANGUAGES]
ALL_INDIA = "IN"
LANE_FILES = ["in_cover.json", "in_services.json", "ap_schemes.json", "ap_places.json"]
TEXT_FIELDS = ["title", "summary", "gives", "who", "caveat"]
LIST_FIELDS = ["steps", "carry"]
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]*$")


def read_json(path: Path) -> Any:
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def content_text(record: dict) -> str:
    """English text that gets embedded. One fixed template."""
    def en(field: str) -> str:
        return str((record.get(field) or {}).get("en") or "").strip()

    tags = ", ".join(str(t) for t in (record.get("service_tags") or []))
    return f"{en('title')}. {en('summary')} {en('gives')}. {en('who')}. Tags: {tags}"


def text_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def lane_files(data_dir: Path) -> list[str]:
    """The India-wide and Andhra Pradesh files, then every state_*.json that exists."""
    return LANE_FILES + sorted(f.name for f in (data_dir / "records").glob("state_*.json"))


_language_cache: dict[str, tuple[tuple, dict[str, dict]]] = {}


def load_language_files(data_dir: Path | None = None) -> dict[str, dict]:
    """data/lang/<code>.json by language code. Read again only when a file changes."""
    folder = (data_dir or config.data_dir()) / "lang"
    files = sorted(f for f in folder.glob("*.json") if f.stem in LANGS) if folder.is_dir() else []
    sig = tuple((f.name, f.stat().st_mtime_ns, f.stat().st_size) for f in files)
    hit = _language_cache.get(str(folder))
    if hit and hit[0] == sig:
        return hit[1]
    out: dict[str, dict] = {}
    for f in files:
        try:
            data = read_json(f)
        except (OSError, ValueError):
            continue  # build_records.py reports broken files
        if isinstance(data, dict):
            out[f.stem] = data
    _language_cache[str(folder)] = (sig, out)
    return out


def _with_names(names: dict, part: str, key: str, languages: dict[str, dict]) -> dict:
    out = dict(names)
    for code, data in languages.items():
        text = (data.get(part) or {}).get(key)
        if isinstance(text, str) and text.strip() and not out.get(code):
            out[code] = text.strip()
    return out


def load_needs(data_dir: Path | None = None) -> list[dict]:
    path = (data_dir or config.data_dir()) / "needs.json"
    if not path.is_file():
        return []
    languages = load_language_files(data_dir)
    return [{**n, "label": _with_names(n.get("label") or {}, "needs", n.get("id", ""), languages)} for n in read_json(path)]


def load_states(data_dir: Path | None = None) -> list[dict]:
    """Normalise data/states.json into [{"id","name":{en,te,hi},"districts":[{"id","name":{...}}]}].

    The ap_places lane owns the file and its exact shape was not fixed, so accept the common shapes.
    """
    path = (data_dir or config.data_dir()) / "states.json"
    if not path.is_file():
        return []
    raw = read_json(path)
    if isinstance(raw, dict) and "states" in raw:
        raw = raw["states"]
    items: list[tuple[str, Any]] = []
    if isinstance(raw, dict):
        items = list(raw.items())
    elif isinstance(raw, list):
        items = [(str(s.get("id") or s.get("code") or ""), s) for s in raw if isinstance(s, dict)]
    out = []
    for code, s in items:
        s = s if isinstance(s, dict) else {"districts": s}
        name = s.get("name") or s.get("label") or {"en": code}
        if isinstance(name, str):
            name = {"en": name}
        districts = []
        for d in s.get("districts") or []:
            if isinstance(d, str):
                districts.append({"id": d, "name": {"en": d}})
            elif isinstance(d, dict):
                dname = d.get("name") or d.get("label") or d.get("en") or d.get("id")
                if isinstance(dname, str):
                    dname = {"en": dname}
                did = d.get("id") or (dname or {}).get("en")
                if did:
                    districts.append({"id": str(did), "name": dname or {"en": str(did)}})
        out.append({"id": code, "name": _with_names(name, "states", code, load_language_files(data_dir)),
                    "language": s.get("language") or "en", "districts": districts})
    return out


def district_names(states: list[dict]) -> dict[str, set[str]]:
    """state id -> set of accepted district spellings (id and English name)."""
    out: dict[str, set[str]] = {}
    for s in states:
        names = set()
        for d in s["districts"]:
            names.add(d["id"])
            if d["name"].get("en"):
                names.add(d["name"]["en"])
        out[s["id"]] = names
    return out


def validate_record(rec: Any, need_ids: set[str], districts_by_state: dict[str, set[str]]) -> list[str]:
    """Every problem with one record, as readable sentences. related_ids are checked by the caller."""
    if not isinstance(rec, dict):
        return ["record is not a JSON object"]
    p: list[str] = []
    rid = rec.get("id")
    if not isinstance(rid, str) or not ID_RE.match(rid):
        p.append(f"id {rid!r} must be lowercase letters, digits and hyphens")
    if rec.get("stop") not in STOPS:
        p.append(f"stop {rec.get('stop')!r} must be one of {', '.join(STOPS)}")
    if rec.get("record_type") not in RECORD_TYPES:
        p.append(f"record_type {rec.get('record_type')!r} must be one of {', '.join(RECORD_TYPES)}")
    if not isinstance(rec.get("scheme_name"), str):
        p.append("scheme_name must be text (may be empty)")
    state = rec.get("state")
    if state != ALL_INDIA and state not in districts_by_state:
        p.append(f"state {state!r} must be IN or a code in data/states.json")
    skip = rec.get("excluded_states", [])
    if not isinstance(skip, list) or any(x not in districts_by_state for x in skip):
        p.append("excluded_states must be a list of codes in data/states.json")
    d = rec.get("districts")
    if not isinstance(d, list) or not d:
        p.append("districts must be a non-empty list, use [\"all\"] for the whole state")
    elif d != ["all"]:
        if "all" in d:
            p.append("districts mixes \"all\" with named districts")
        known = districts_by_state.get(state or "", set())
        for name in d:
            if name not in known:
                p.append(f"district {name!r} is not in data/states.json for {state}")
    needs = rec.get("needs")
    if not isinstance(needs, list) or not needs:
        p.append("needs must be a non-empty list")
    else:
        for n in needs:
            if n not in need_ids:
                p.append(f"need {n!r} is not in data/needs.json")
    tags = rec.get("service_tags")
    if not isinstance(tags, list) or not all(isinstance(t, str) for t in tags):
        p.append("service_tags must be a list of text")
    for field in TEXT_FIELDS:
        val = rec.get(field)
        if not isinstance(val, dict) or not isinstance(val.get("en"), str) or not all(
            k in LANGS and isinstance(v, str) for k, v in val.items()
        ):
            p.append(f"{field} must have en text, and only known language codes")
    title_en = ((rec.get("title") or {}).get("en") or "") if isinstance(rec.get("title"), dict) else ""
    if not title_en.strip():
        p.append("title.en is empty")
    if len(title_en) > 60:
        p.append(f"title.en has {len(title_en)} characters, the limit is 60")
    if isinstance(rec.get("summary"), dict) and not (rec["summary"].get("en") or "").strip():
        p.append("summary.en is empty")
    if isinstance(rec.get("who"), dict) and (rec["who"].get("en") or "").strip():
        if re.search(r"\b(you qualify|eligible|guaranteed)\b", rec["who"]["en"], re.I):
            p.append("who.en must say who it is meant for, never that someone qualifies or is guaranteed")
    for field in LIST_FIELDS:
        val = rec.get(field)
        if not isinstance(val, dict) or not isinstance(val.get("en"), list) or not all(
            k in LANGS and isinstance(v, list) and all(isinstance(x, str) for x in v) for k, v in val.items()
        ):
            p.append(f"{field} must have an en list of text, and only known language codes")
    steps_en = ((rec.get("steps") or {}).get("en") or []) if isinstance(rec.get("steps"), dict) else []
    if len(steps_en) > 4:
        p.append(f"steps.en has {len(steps_en)} items, use four at most")
    contact = rec.get("contact")
    if not isinstance(contact, dict) or "phone" not in contact or "url" not in contact:
        p.append("contact must have phone and url (null when unknown)")
    else:
        if contact["phone"] is not None and not isinstance(contact["phone"], str):
            p.append("contact.phone must be text or null")
        if contact["url"] is not None and not (isinstance(contact["url"], str) and contact["url"].startswith("http")):
            p.append("contact.url must be a web address or null")
    src = rec.get("source")
    if not isinstance(src, dict):
        p.append("source is missing")
    else:
        if not (src.get("name") or "").strip():
            p.append("source.name is empty")
        if not str(src.get("url") or "").startswith("http"):
            p.append("source.url must be the exact official page address")
        pub = src.get("published")
        if pub is not None and not (isinstance(pub, str) and DATE_RE.match(pub)):
            p.append("source.published must be YYYY-MM-DD or null")
    if not (isinstance(rec.get("checked_on"), str) and DATE_RE.match(rec["checked_on"])):
        p.append("checked_on must be YYYY-MM-DD")
    rel = rec.get("related_ids")
    if not isinstance(rel, list) or not all(isinstance(x, str) for x in rel):
        p.append("related_ids must be a list of record ids")
    ts = rec.get("translation_status")
    if not isinstance(ts, dict):
        p.append("translation_status must be an object like {\"te\": \"drafted\", \"hi\": \"drafted\"}")
    return p


def records_path(data_dir: Path | None = None) -> Path:
    return (data_dir or config.data_dir()) / "records.json"


def vectors_path(data_dir: Path | None = None) -> Path:
    return (data_dir or config.data_dir()) / "vectors.npz"


def load_records(data_dir: Path | None = None) -> list[dict]:
    path = records_path(data_dir)
    if not path.is_file():
        return []
    data = read_json(path)
    return data if isinstance(data, list) else []
