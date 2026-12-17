"""Builds extra/careroute_slides.pptx (7 slides). Safe to run again.

Run from the project folder:
    .venv/bin/python extra/make_slides.py

Reads, if present:
    evaluation/results.json        slide 5 (otherwise it points to the About page)
    docs/screenshots/home.png      slide 2
    docs/screenshots/results.png   slide 3 (otherwise a drawn line of four stops)
    docs/screenshots/phone.png     slide 3, beside results.png
    docs/screenshots/states.png    slide 7
Counts on slide 1 come from data/records.json, data/states.json and
src/frontend/src/i18n/*.json, so they match the data each time it runs.

Needs python-pptx. Uses Arial, which every computer has. Indian-language
text falls back to the computer's own Indian-script font (Nirmala UI on
Windows, the system fonts on a Mac).
"""

from __future__ import annotations

import json
from pathlib import Path

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.oxml.ns import qn
from pptx.util import Emu, Inches, Pt

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "extra" / "careroute_slides.pptx"
RESULTS = ROOT / "evaluation" / "results.json"
SHOTS = ROOT / "docs" / "screenshots"
RECORDS = ROOT / "data" / "records.json"
STATES = ROOT / "data" / "states.json"
I18N = ROOT / "src" / "frontend" / "src" / "i18n"


def counts() -> dict:
    """Numbers read from the data, never typed in."""
    out = {"records": None, "india": None, "places": None, "own": None, "langs": None}
    try:
        recs = json.loads(RECORDS.read_text(encoding="utf-8"))
        out["records"] = len(recs)
        out["india"] = sum(r.get("state") == "IN" for r in recs)
        have = {r.get("state") for r in recs}
        states = json.loads(STATES.read_text(encoding="utf-8"))
        out["places"] = len(states)
        out["own"] = sum(st.get("id") in have for st in states)
    except Exception:
        pass
    try:
        out["langs"] = len(list(I18N.glob("*.json"))) or None
    except Exception:
        pass
    return out

YELLOW = RGBColor(0xFF, 0xCC, 0x00)
BLACK = RGBColor(0x00, 0x00, 0x00)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)
GREY = RGBColor(0xEC, 0xEE, 0xF0)
BLUE = RGBColor(0x0A, 0x3F, 0x8F)
RED = RGBColor(0xC8, 0x10, 0x2E)
TEXT_GREY = RGBColor(0x4A, 0x4F, 0x55)

FONT = "Arial"
INDIC_FONT = "Nirmala UI"

NOTICE = (
    "CareRoute is an information retrieval prototype. It does not confirm "
    "eligibility, coverage, hospital availability or treatment costs. "
    "Verify with the scheme authority/hospital."
)

W, H = Inches(13.333), Inches(7.5)
MARGIN = Inches(0.6)


# ---------- small helpers ----------

def _set_cs_font(run) -> None:
    """Point Telugu/Devanagari text at an Indian-script font."""
    rpr = run._r.get_or_add_rPr()
    for tag in ("a:cs",):
        el = rpr.find(qn(tag))
        if el is None:
            el = rpr.makeelement(qn(tag), {})
            rpr.append(el)
        el.set("typeface", INDIC_FONT)


def text(slide, x, y, w, h, lines, size=18, bold=False, color=BLACK,
         align=PP_ALIGN.LEFT, anchor=MSO_ANCHOR.TOP, space_after=6):
    """Add a text box. `lines` is a string or a list of strings or
    (string, {size, bold, color}) pairs, one paragraph each."""
    box = slide.shapes.add_textbox(x, y, w, h)
    tf = box.text_frame
    tf.word_wrap = True
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    tf.vertical_anchor = anchor
    if isinstance(lines, str):
        lines = [lines]
    for i, item in enumerate(lines):
        if isinstance(item, tuple):
            s, opt = item
        else:
            s, opt = item, {}
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.alignment = align
        p.space_after = Pt(opt.get("space_after", space_after))
        r = p.add_run()
        r.text = s
        r.font.name = FONT
        r.font.size = Pt(opt.get("size", size))
        r.font.bold = opt.get("bold", bold)
        r.font.color.rgb = opt.get("color", color)
        _set_cs_font(r)
    return box


def rect(slide, x, y, w, h, fill, line=None, shape=MSO_SHAPE.RECTANGLE, line_w=None):
    s = slide.shapes.add_shape(shape, x, y, w, h)
    if fill is None:
        s.fill.background()
    else:
        s.fill.solid()
        s.fill.fore_color.rgb = fill
    if line is None:
        s.line.fill.background()
    else:
        s.line.color.rgb = line
        s.line.width = line_w or Pt(2)
    s.shadow.inherit = False
    return s


def board(slide, lines, x=None, y=Inches(0.45), w=None, h=Inches(1.25),
          size=36, footer=None):
    """The station name board: a yellow plate with a black inset line."""
    x = MARGIN if x is None else x
    w = (W - 2 * MARGIN) if w is None else w
    rect(slide, x, y, w, h, YELLOW)
    inset = Inches(0.09)
    frame = rect(slide, x + inset, y + inset, w - 2 * inset, h - 2 * inset,
                 None, line=BLACK, shape=MSO_SHAPE.ROUNDED_RECTANGLE, line_w=Pt(2.5))
    frame.adjustments[0] = 0.08
    body_h = h - 2 * inset - (Inches(0.42) if footer else 0)
    text(slide, x + inset, y + inset, w - 2 * inset, body_h,
         [(s, {"size": size, "bold": True, "space_after": 0}) for s in lines],
         align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE)
    if footer:
        fy = y + h - inset - Inches(0.42)
        third = (w - 2 * inset - Inches(0.4)) / 3
        for i, (s, al) in enumerate(zip(footer, (PP_ALIGN.LEFT, PP_ALIGN.CENTER, PP_ALIGN.RIGHT))):
            text(slide, x + inset + Inches(0.2) + int(third * i), fy, int(third), Inches(0.35),
                 s, size=14, bold=True, align=al)


def picture_fit(slide, path: Path, x, y, w, h):
    """Place an image inside the box, keeping its shape."""
    try:
        from PIL import Image
        with Image.open(path) as im:
            iw, ih = im.size
    except Exception:
        return slide.shapes.add_picture(str(path), x, y, width=w)
    scale = min(w / iw, h / ih)
    pw, ph = int(iw * scale), int(ih * scale)
    return slide.shapes.add_picture(str(path), x + (w - pw) // 2, y + (h - ph) // 2, pw, ph)


def find_shot(*names: str) -> Path | None:
    for n in names:
        p = SHOTS / n
        if p.exists():
            return p
    return None


def new_slide(prs):
    s = prs.slides.add_slide(prs.slide_layouts[6])  # blank
    bg = s.background.fill
    bg.solid()
    bg.fore_color.rgb = WHITE
    return s


# ---------- results ----------

METRICS = [
    ("Top result relevant", ("top1", "top_1", "top1_relevance", "top_1_relevance", "p_at_1", "top1_accuracy")),
    ("In first 3", ("hit_at_3", "hit@3", "hit3", "hit_rate_at_3", "hit_rate@3")),
    ("Recall at 5", ("recall_at_5", "recall@5", "recall5")),
    ("Out of scope turned away", ("out_of_scope_turned_away", "oos_rejected", "out_of_scope_rejected", "out_of_scope_correct", "oos_correct_rate", "oos_rejection_rate")),
]


LANG_NAMES = {
    "en": "English", "te": "Telugu", "hi": "Hindi",
    "as": "Assamese", "bn": "Bengali", "brx": "Bodo", "doi": "Dogri", "gu": "Gujarati",
    "kn": "Kannada", "ks": "Kashmiri", "kok": "Konkani", "mai": "Maithili", "ml": "Malayalam",
    "mni": "Manipuri", "mr": "Marathi", "ne": "Nepali", "or": "Odia", "pa": "Punjabi",
    "sa": "Sanskrit", "sat": "Santali", "sd": "Sindhi", "ta": "Tamil", "ur": "Urdu",
    "te-Latn": "Telugu in English letters", "hi-Latn": "Hindi in English letters",
    "roman": "English letters", "romanized": "English letters",
    "oos": "Out of scope", "out_of_scope": "Out of scope", "all": "All questions",
}


def _pick(d: dict, keys):
    for k in keys:
        if k in d and isinstance(d[k], (int, float)):
            return d[k]
    return None


def _fmt(v):
    if v is None:
        return "n/a"
    if isinstance(v, float) and 0 <= v <= 1:
        return f"{v * 100:.0f}%"
    return str(v)


def load_results():
    """Return (rows, languages, note) or None if there is nothing to show.
    Only numbers found in evaluation/results.json are used."""
    if not RESULTS.exists():
        return None
    try:
        data = json.loads(RESULTS.read_text(encoding="utf-8"))
    except Exception:
        return None
    by_lang = None
    for path in (("systems", "careroute"), ("by_language",), ("languages",), ("summary", "by_language"),
                 ("careroute", "by_language"), ("metrics", "by_language")):
        cur = data
        for k in path:
            cur = cur.get(k) if isinstance(cur, dict) else None
        if isinstance(cur, dict) and cur:
            by_lang = cur
            break
    if not by_lang:
        return None
    rows = []
    for lang, m in by_lang.items():
        if not isinstance(m, dict):
            continue
        vals = [_pick(m, keys) for _, keys in METRICS]
        n = _pick(m, ("n", "count", "questions", "n_queries"))
        if n is None and isinstance(m.get("n_in_scope"), int):
            n = m["n_in_scope"] + (m.get("n_out_of_scope") or 0)
        if any(v is not None for v in vals):
            rows.append([LANG_NAMES.get(str(lang), str(lang))] + [_fmt(v) for v in vals] + [str(n) if n is not None else "n/a"])
    if not rows:
        return None
    rows = rows[:7]  # keeps the table on the slide
    ts = data.get("test_size") if isinstance(data, dict) else None
    size = ts.get("total") if isinstance(ts, dict) else _pick(data, ("n", "n_queries", "total"))
    note = "Some languages have only one or two test questions, so their numbers can swing a lot." if rows else ""
    return rows, [r[0] for r in rows], note


# ---------- slides ----------

def slide_problem(prs):
    s = new_slide(prs)
    c = counts()
    board(s, ["केयररूट", "CAREROUTE"], y=Inches(0.4), h=Inches(3.0), size=40,
          footer=["All of India",
                  f"{c['places']} states and union territories" if c["places"] else "Every state and union territory",
                  f"{c['langs']} languages on screen" if c["langs"] else "Many languages on screen"])
    # posts under the board
    for px in (Inches(2.4), W - Inches(2.4) - Inches(0.18)):
        rect(s, px, Inches(3.4), Inches(0.18), Inches(0.35), BLACK)
    text(s, MARGIN, Inches(4.05), Inches(5.6), Inches(1.6),
         [("78.9%", {"size": 60, "bold": True, "space_after": 0}),
          ("had heard of PM-JAY", {"size": 20, "color": TEXT_GREY})])
    text(s, Inches(4.6), Inches(4.05), Inches(4.0), Inches(1.6),
         [("1.3%", {"size": 60, "bold": True, "space_after": 0}),
          ("had used it", {"size": 20, "color": TEXT_GREY})])
    text(s, Inches(8.4), Inches(4.15), W - Inches(8.4) - MARGIN, Inches(1.6),
         "Far more people had heard of the scheme than had used it.",
         size=22, bold=True)
    text(s, MARGIN, Inches(6.35), W - 2 * MARGIN, Inches(0.7),
         "802 households near Patna, Bihar. Percentages are of 459 eligible participants. Prasad and others, Cureus 2023. "
         "The paper does not say how many needed hospital care.",
         size=12, color=TEXT_GREY)


def slide_question(prs):
    s = new_slide(prs)
    board(s, ["One family's question"])
    home = find_shot("home.png")
    qw = Inches(6.6) if home else W - 2 * MARGIN
    q = rect(s, MARGIN, Inches(2.1), qw, Inches(2.0), GREY)
    text(s, MARGIN + Inches(0.35), Inches(2.1), qw - Inches(0.7), Inches(2.0),
         "My mother needs dialysis. We live in a small town in Andhra Pradesh and "
         "cannot afford repeated travel. What government support or nearby services "
         "should we check?", size=24 if not home else 20, anchor=MSO_ANCHOR.MIDDLE)
    # the four questions on a short rail line
    stops = [("Who can pay", "ఎవరు చెల్లిస్తారు"), ("Where to go", "ఎక్కడికి వెళ్ళాలి"),
             ("What to carry", "ఏమి తీసుకెళ్ళాలి"), ("Who to call", "ఎవరికి ఫోన్ చేయాలి")]
    lx, ly = MARGIN + Inches(0.2), Inches(4.95)
    lw = qw - Inches(0.4)
    rect(s, lx, ly - Inches(0.05), lw, Inches(0.1), BLUE)
    step = lw / (len(stops) - 1) if len(stops) > 1 else lw
    for i, (en, te) in enumerate(stops):
        cx = lx + int(step * i)
        rect(s, cx - Inches(0.17), ly - Inches(0.17), Inches(0.34), Inches(0.34), WHITE,
             line=BLUE, shape=MSO_SHAPE.OVAL, line_w=Pt(5))
        al = PP_ALIGN.LEFT if i == 0 else (PP_ALIGN.RIGHT if i == len(stops) - 1 else PP_ALIGN.CENTER)
        bx = cx if i == 0 else (cx - Inches(2.2) if i == len(stops) - 1 else cx - Inches(1.1))
        text(s, bx, ly + Inches(0.35), Inches(2.2), Inches(1.0),
             [(en, {"size": 18, "bold": True, "space_after": 2}), (te, {"size": 15, "color": TEXT_GREY})],
             align=al)
    if home:
        picture_fit(s, home, MARGIN + qw + Inches(0.4), Inches(2.1),
                    W - 2 * MARGIN - qw - Inches(0.4), Inches(4.6))


def slide_route(prs):
    s = new_slide(prs)
    board(s, ["డయాలసిస్   डायलिसिस   DIALYSIS"])
    shot = find_shot("results.png")
    if shot is None:
        pngs = sorted(p for p in SHOTS.glob("*.png") if p.name != "home.png") if SHOTS.exists() else []
        shot = pngs[0] if pngs else None
    phone = find_shot("phone.png")
    if shot and phone:
        pw = Inches(3.2)
        picture_fit(s, shot, MARGIN, Inches(2.0), W - 2 * MARGIN - pw - Inches(0.3), Inches(5.1))
        picture_fit(s, phone, W - MARGIN - pw, Inches(2.0), pw, Inches(5.1))
        return
    if shot:
        picture_fit(s, shot, MARGIN, Inches(2.0), W - 2 * MARGIN, Inches(5.1))
        return
    # empty slot: draw the line so the slide still reads
    lx = MARGIN + Inches(0.4)
    rect(s, lx - Inches(0.06), Inches(2.25), Inches(0.12), Inches(4.4), BLUE)
    for i, name in enumerate(["Who can pay", "Where to go", "What to carry", "Who to call"]):
        cy = Inches(2.25) + int(Inches(4.4) / 3 * i)
        rect(s, lx - Inches(0.2), cy - Inches(0.2), Inches(0.4), Inches(0.4), WHITE,
             line=BLUE, shape=MSO_SHAPE.OVAL, line_w=Pt(6))
        text(s, lx + Inches(0.45), cy - Inches(0.25), Inches(3.5), Inches(0.5), name,
             size=24, bold=True, anchor=MSO_ANCHOR.MIDDLE)
    slot = rect(s, Inches(5.0), Inches(2.0), W - Inches(5.0) - MARGIN, Inches(4.9), GREY)
    text(s, Inches(5.3), Inches(2.0), W - Inches(5.6) - MARGIN, Inches(4.9),
         ["Each card names its official source and the date it was checked.",
          ("Pick a state, or keep All of India.",
           {"size": 18, "bold": False, "color": TEXT_GREY})],
         size=24, bold=True, anchor=MSO_ANCHOR.MIDDLE, space_after=14)


def slide_how(prs):
    s = new_slide(prs)
    board(s, ["What happens to a question"])
    steps = [
        ("Question in any of 22 Indian languages or English", GREY, BLACK),
        ("Phone, Aadhaar and email patterns removed", GREY, BLACK),
        ("Param 2 Embedding turns the question and each sentence into vectors", BLACK, WHITE),
        ("Compared with every record and every need", GREY, BLACK),
        ("Four stops: pay, go, carry, call", GREY, BLACK),
    ]
    n = len(steps)
    gap = Inches(0.3)
    bw = (W - 2 * MARGIN - gap * (n - 1)) / n
    y = Inches(2.3)
    for i, (label, fill, fg) in enumerate(steps):
        x = MARGIN + int((bw + gap) * i)
        rect(s, x, y, int(bw), Inches(1.9), fill)
        text(s, x + Inches(0.2), y, int(bw) - Inches(0.4), Inches(1.9), label,
             size=17, bold=True, color=fg, anchor=MSO_ANCHOR.MIDDLE)
        if i < n - 1:
            ax = x + int(bw) + Inches(0.04)
            rect(s, ax, y + Inches(0.85), gap - Inches(0.08), Inches(0.2), BLUE)
    # the once-only part
    rect(s, MARGIN, Inches(4.65), W - 2 * MARGIN, Inches(1.0), None, line=BLUE, line_w=Pt(2))
    text(s, MARGIN + Inches(0.3), Inches(4.65), W - 2 * MARGIN - Inches(0.6), Inches(1.0),
         "Before release: the English text of every record, and one English description of each need, "
         "go through Param 2 Embedding once. The vectors are saved and reused for every search.",
         size=16, anchor=MSO_ANCHOR.MIDDLE)
    text(s, MARGIN, Inches(6.05), W - 2 * MARGIN, Inches(0.9),
         ["Param 2 Embedding is the only model in CareRoute.",
          ("It finds checked records. It does not write answers.", {"color": TEXT_GREY})],
         size=18, bold=True)


def slide_results(prs):
    s = new_slide(prs)
    board(s, ["Results"])
    res = load_results()
    if res is None:
        text(s, MARGIN, Inches(2.2), W - 2 * MARGIN, Inches(1.2), "See the About page", size=48, bold=True)
        text(s, MARGIN, Inches(3.5), W - 2 * MARGIN, Inches(1.8),
             ["Test questions in many languages, some of them out of scope.",
              "Compared with two keyword searches. Every failure is listed.",
              "Full numbers are in the evaluation folder."],
             size=20, color=TEXT_GREY, space_after=10)
    else:
        rows, _langs, note = res
        header = ["Language"] + [m for m, _ in METRICS] + ["Questions"]
        tw, th = W - 2 * MARGIN - Inches(0.4), Inches(0.5) * (len(rows) + 1)
        tbl = s.shapes.add_table(len(rows) + 1, len(header), MARGIN, Inches(2.1), tw, th).table
        first = Inches(2.6)
        rest = int((tw - first) / (len(header) - 1))
        for c in range(len(header)):
            tbl.columns[c].width = first if c == 0 else rest
        for c, h in enumerate(header):
            tbl.cell(0, c).text = h
        for r, row in enumerate(rows, start=1):
            for c, v in enumerate(row):
                tbl.cell(r, c).text = v
        for r in range(len(rows) + 1):
            for c in range(len(header)):
                cell = tbl.cell(r, c)
                cell.fill.solid()
                cell.fill.fore_color.rgb = BLACK if r == 0 else (WHITE if r % 2 else GREY)
                for p in cell.text_frame.paragraphs:
                    for run in p.runs:
                        run.font.name = FONT
                        run.font.size = Pt(15)
                        run.font.bold = r == 0
                        run.font.color.rgb = WHITE if r == 0 else BLACK
        if note:
            text(s, MARGIN, Inches(6.15), W - 2 * MARGIN, Inches(0.4), note, size=14, bold=True, color=TEXT_GREY)
    text(s, MARGIN, Inches(6.6), W - 2 * MARGIN, Inches(0.8), NOTICE, size=14, color=TEXT_GREY)


def slide_limits(prs):
    s = new_slide(prs)
    board(s, ["Limits and safety"])
    text(s, MARGIN, Inches(2.1), Inches(7.6), Inches(4.0),
         ["Never says anyone qualifies. Shows who a source says a scheme is meant for.",
          "No medical advice, diagnosis or triage.",
          "Card text in Indian languages was drafted with AI coding tools. Most is not yet checked by a person, and each card says so.",
          "Questions are never stored. Phone, Aadhaar and email patterns are removed first.",
          "If the model is down, the app says so. No other model steps in."],
         size=18, space_after=14)
    rect(s, Inches(8.7), Inches(2.1), W - Inches(8.7) - MARGIN, Inches(2.4), WHITE, line=RED, line_w=Pt(4))
    text(s, Inches(8.95), Inches(2.1), W - Inches(9.2) - MARGIN, Inches(2.4),
         [("Emergency?", {"size": 26, "bold": True, "color": RED, "space_after": 0}),
          ("Call 108", {"size": 54, "bold": True, "color": RED})],
         anchor=MSO_ANCHOR.MIDDLE)
    text(s, MARGIN, Inches(6.3), W - 2 * MARGIN, Inches(0.8), NOTICE, size=14, color=TEXT_GREY)


def slide_next(prs):
    s = new_slide(prs)
    board(s, ["What comes next"])
    states = find_shot("states.png")
    if states:
        picture_fit(s, states, Inches(5.2), Inches(2.1), Inches(3.2), Inches(3.9))
    text(s, MARGIN, Inches(2.1), Inches(4.3) if states else Inches(7.6), Inches(4.2),
         ["Native speakers check the text in every language.",
          "Every state as detailed as Andhra Pradesh, with the same checks.",
          "Every record rechecked against its source on a schedule.",
          "Tested with families and hospital help desks."],
         size=20, space_after=16)
    rect(s, Inches(8.7), Inches(2.1), W - Inches(8.7) - MARGIN, Inches(2.6), GREY)
    text(s, Inches(8.95), Inches(2.1), W - Inches(9.2) - MARGIN, Inches(2.6),
         [("Team", {"size": 22, "bold": True}),
          ("[FILL]", {"size": 20}),
          ("[FILL]", {"size": 20})],
         anchor=MSO_ANCHOR.MIDDLE)
    text(s, MARGIN, Inches(6.2), W - 2 * MARGIN, Inches(0.8),
         ["Code and documents: [FILL link]", "Emergency? Call 108"],
         size=16, color=TEXT_GREY, space_after=4)


def main() -> Path:
    prs = Presentation()
    prs.slide_width, prs.slide_height = W, H
    slide_problem(prs)
    slide_question(prs)
    slide_route(prs)
    slide_how(prs)
    slide_results(prs)
    slide_limits(prs)
    slide_next(prs)
    prs.core_properties.title = "CareRoute"
    prs.core_properties.author = "CareRoute team"
    OUT.parent.mkdir(parents=True, exist_ok=True)
    prs.save(OUT)
    print(f"Saved {OUT} with {len(prs.slides)} slides.")
    print("Results slide:", "from evaluation/results.json" if load_results() else "run pending")
    return OUT


if __name__ == "__main__":
    main()
