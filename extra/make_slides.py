"""Build extra/careroute_slides.pptx. Every number is read from the data and the test results.

  .venv/bin/python extra/make_slides.py      (needs python-pptx)
"""
import json
import sys
from pathlib import Path
from urllib.parse import urlparse

from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.dml.color import RGBColor
from pptx.enum.chart import XL_CHART_TYPE, XL_LABEL_POSITION
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Inches, Pt

ROOT = Path(__file__).resolve().parents[1]
ART = ROOT / "extra" / "art"
YELLOW, BLACK, WHITE, BLUE, GREY, SOFT, PALE = "FFCC00", "000000", "FFFFFF", "0A3F8F", "4A4F55", "EEF0F2", "FFE88A"
FONT = "Arial"
R = json.loads((ROOT / "data/records.json").read_text()); S = json.loads((ROOT / "data/states.json").read_text())
E = json.loads((ROOT / "evaluation/results.json").read_text()); D = json.loads((ROOT / "evaluation/documents.json").read_text())
own = {r["state"] for r in R} - {"IN"}; sites = len({urlparse(r["source"]["url"]).netloc for r in R})
score = {k: round(E["systems"][k]["all"]["top1"] * 100) for k in ("careroute", "bm25_all", "bm25_en")}
langs = sorted(E["languages"]["rows"], key=lambda r: (-r["counts"]["all_first"], r["name"]))
off = (sum(r["counts"]["off_topic_turned_away"] for r in langs), sum(r["counts"]["off_topic"] for r in langs))
rgb = RGBColor.from_string


def build(only=None):
    prs = Presentation(); prs.slide_width, prs.slide_height = Inches(13.333), Inches(7.5); made = []

    def slide(bg, title, color, y=0.62, size=34, w=11.7, x=0.8, h=1.0, notes=""):
        s = prs.slides.add_slide(prs.slide_layouts[5]); s.background.fill.solid(); s.background.fill.fore_color.rgb = rgb(bg)
        t = s.shapes.title; t.left, t.top, t.width, t.height = (Inches(v) for v in (x, y, w, h)); put(t.text_frame, [[(title, size, True, color)]]); s.notes_slide.notes_text_frame.text = notes; made.append(s); return s

    def put(tf, paras, align=PP_ALIGN.LEFT, anchor=MSO_ANCHOR.TOP, gap=0, line=None):
        tf.word_wrap = True; tf.vertical_anchor = anchor; tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
        for i, runs in enumerate(paras):
            p = tf.paragraphs[0] if i == 0 else tf.add_paragraph(); p.alignment = align; p.space_after = Pt(gap)
            if line: p.line_spacing = line
            for text, size, bold, color in runs:
                r = p.add_run(); r.text = text; f = r.font; f.size, f.bold, f.name, f.color.rgb = Pt(size), bold, FONT, rgb(color)

    def text(s, x, y, w, h, paras, **k):
        b = s.shapes.add_textbox(*(Inches(v) for v in (x, y, w, h))); put(b.text_frame, paras, **k); return b

    def box(s, x, y, w, h, fill=None, line=None, width=0, shape=MSO_SHAPE.RECTANGLE, r=0.06):
        b = s.shapes.add_shape(shape, *(Inches(v) for v in (x, y, w, h))); b.shadow.inherit = False
        if shape == MSO_SHAPE.ROUNDED_RECTANGLE: b.adjustments[0] = r
        if fill: b.fill.solid(); b.fill.fore_color.rgb = rgb(fill)
        else: b.fill.background()
        if line: b.line.color.rgb = rgb(line); b.line.width = Pt(width)
        else: b.line.fill.background()
        return b

    def pic(s, name, x, y, w, alt):
        p = s.shapes.add_picture(str(ART / name), Inches(x), Inches(y), width=Inches(w)); p._element.nvPicPr.cNvPr.set("descr", alt); return p

    ROUND = MSO_SHAPE.ROUNDED_RECTANGLE
    # 1 -------------------------------------------------------------- title
    s = slide(YELLOW, "CareRoute", BLACK, y=1.5, size=76, w=6.2, h=1.3, notes="CareRoute helps a family find official health schemes and services by asking in their own language.")
    box(s, 0.3, 0.3, 12.733, 6.9, line=BLACK, width=5, shape=ROUND, r=0.03)
    text(s, 0.8, 2.95, 5.6, 1.9, [[("Health help across India,", 26, True, BLACK)], [("asked in your own language", 26, True, BLACK)], [("Who can pay, where to go, what to carry, who to call", 17, False, BLACK)]], gap=8)
    text(s, 0.8, 6.15, 6, 0.6, [[("BharatGen Embeddathon 2026", 14, True, BLACK)], [("Built on Param 2 Embedding", 14, False, BLACK)]], gap=2)
    pic(s, "scripts.png", 6.95, 1.32, 5.75, "The question 'What does your family need?' written in twelve Indian languages")
    # 2 -------------------------------------------------------------- need
    s = slide(BLACK, "People know the scheme's name. Few get to use it", WHITE, notes="Prasad and others, Cureus 2023. The paper does not say how many needed hospital care.")
    full = 11.7
    box(s, 0.8, 2.0, full * 0.789, 1.35, fill=YELLOW); text(s, 1.1, 2.0, 5, 1.35, [[("78.9%", 60, True, BLACK)]], anchor=MSO_ANCHOR.MIDDLE); text(s, 4.35, 2.0, 5.4, 1.35, [[("had heard of PM-JAY", 22, True, BLACK)]], anchor=MSO_ANCHOR.MIDDLE)
    box(s, 0.8, 3.65, full * 0.013, 1.35, fill=YELLOW); text(s, 1.25, 3.65, 3, 1.35, [[("1.3%", 60, True, YELLOW)]], anchor=MSO_ANCHOR.MIDDLE); text(s, 4.35, 3.65, 5, 1.35, [[("had used it", 22, True, WHITE)]], anchor=MSO_ANCHOR.MIDDLE)
    text(s, 0.8, 5.5, 8.6, 0.7, [[("Every family asks the same next questions: who pays, where do we go, what do we bring, who do we call?", 18, False, WHITE)]])
    text(s, 0.8, 6.6, 11.7, 0.5, [[("Eligible participants, 802 households near Patna. The study does not say how many needed hospital care. Prasad and others, Cureus 2023", 12, False, "B9BEC4")]])
    # 3 -------------------------------------------------------------- route
    s = slide(WHITE, "One question in, a route out", BLACK, notes="Ask in Tamil and the page turns to Tamil. The same four stops for every need.")
    p = pic(s, "route.png", 0.8, 1.72, 6.75, "CareRoute results in Tamil for a father's heart operation"); p.line.color.rgb = rgb(BLACK); p.line.width = Pt(1.5)
    box(s, 8.42, 2.0, 0.1, 4.55, fill=BLUE)
    for i, (a, b) in enumerate([("Who can pay", "Schemes, cover and cash support, with the amount in plain sight"), ("Where to go", "Hospitals, centres and official finders for the chosen state"), ("What to carry", "The papers the source asks for, as a list to tick"), ("Who to call", "The helpline, large enough to tap")]):
        y = 1.78 + i * 1.3; box(s, 8.2, y, 0.54, 0.54, fill=YELLOW, line=BLUE, width=5, shape=MSO_SHAPE.OVAL)
        text(s, 9.1, y + 0.02, 3.5, 1.1, [[(a, 21, True, BLACK)], [(b, 14, False, GREY)]], gap=3)
    # 4 -------------------------------------------------------------- how
    s = slide(BLUE, "One model finds it. No model writes it", WHITE, notes="Every model call is listed in the README.")
    box(s, 1.6, 3.32, 10.1, 0.1, fill=WHITE)
    for i, (a, b) in enumerate([("Question", "22 Indian languages or English. Phone and Aadhaar numbers removed first"), ("Param 2 Embedding", "One request turns the question into numbers"), ("Closest match", f"{len(R)} checked records, {D['passages']} passages from official documents"), ("Route", "The official facts, with source and check date")]):
        x = 0.8 + i * 3.0; box(s, x, 2.1, 2.7, 2.55, fill=YELLOW, shape=ROUND, r=0.05); box(s, x + 0.09, 2.19, 2.52, 2.37, line=BLACK, width=1.75, shape=ROUND, r=0.04)
        text(s, x + 0.28, 2.42, 2.2, 2.0, [[(a, 20, True, BLACK)], [(b, 14, False, BLACK)]], gap=8)
    text(s, 0.8, 5.35, 11.7, 0.6, [[("No LLM, no translation service, no reranker, no speech model", 24, True, WHITE)]])
    text(s, 0.8, 6.05, 11.7, 0.6, [[("If nothing is close enough, it says so and shows the helplines.", 17, False, WHITE)]])
    # 5 -------------------------------------------------------------- results
    s = slide(WHITE, f"The right record came first {score['careroute']}% of the time", BLACK, notes="Main test: 41 health questions and 8 off-topic questions, none used while building.")
    cd = CategoryChartData(); cd.categories = ["Keyword search, English text", "Keyword search, all languages", "CareRoute"]; cd.add_series("Right record first (%)", (score["bm25_en"], score["bm25_all"], score["careroute"]))
    ch = s.shapes.add_chart(XL_CHART_TYPE.BAR_CLUSTERED, Inches(0.7), Inches(1.75), Inches(5.7), Inches(3.5), cd).chart; ch.has_legend = False; ch.has_title = False
    ch.value_axis.visible = False; ch.value_axis.has_major_gridlines = False; ch.value_axis.maximum_scale, ch.value_axis.minimum_scale = 100, 0
    ca = ch.category_axis; ca.tick_labels.font.size, ca.tick_labels.font.name, ca.tick_labels.font.color.rgb = Pt(14), FONT, rgb(BLACK); ca.format.line.fill.background(); ca.has_major_gridlines = False
    pl = ch.plots[0]; pl.gap_width = 45; pl.has_data_labels = True; dl = pl.data_labels; dl.font.size, dl.font.bold, dl.font.name, dl.font.color.rgb = Pt(22), True, FONT, rgb(BLACK); dl.number_format, dl.number_format_is_linked = '0"%"', False; dl.position = XL_LABEL_POSITION.OUTSIDE_END
    for i, c in enumerate(("C9CED4", "C9CED4", YELLOW)): f = pl.series[0].points[i].format.fill; f.solid(); f.fore_color.rgb = rgb(c)
    text(s, 0.8, 5.5, 5.5, 0.9, [[(f"{E['test_size']['all_questions']} live questions in all. ", 14, True, BLACK), (f"General health questions: right official passage first for {D['right_first']} of {D['health_questions']}.", 14, False, BLACK)]])
    text(s, 6.95, 1.75, 5.6, 0.4, [[("Right record first, out of five questions in each language", 15, True, BLACK)]])
    for i, r in enumerate(langs):
        c = r["counts"]; x, y = 6.95 + (i % 4) * 1.42, 2.22 + (i // 4) * 0.68; n = c["all_first"]
        box(s, x, y, 1.34, 0.6, fill=YELLOW if n == 5 else PALE if n == 4 else WHITE, line=None if n >= 4 else "9AA1A9", width=1, shape=ROUND, r=0.12)
        text(s, x + 0.1, y, 0.95, 0.6, [[(r["name"], 10.5, True, BLACK)]], anchor=MSO_ANCHOR.MIDDLE); text(s, x + 0.9, y, 0.36, 0.6, [[(str(n), 16, True, BLACK)]], align=PP_ALIGN.RIGHT, anchor=MSO_ANCHOR.MIDDLE)
    text(s, 0.8, 6.65, 11.7, 0.5, [[("Main test: 41 health and 8 off-topic questions, none used while building. Four of the five per-language questions resemble ones used while building.", 11, False, GREY)]])
    # 6 -------------------------------------------------------------- states
    s = slide(BLUE, "Every state on its own name board", WHITE, notes="Chandigarh, Goa, Ladakh and Manipur have no records of their own yet.")
    pic(s, "wall.png", 5.15, 1.85, 7.4, "Station name boards of India's states in their own scripts, Hindi and English")
    for i, (n, l) in enumerate([(len(S), "states and territories to choose from"), (len(own), "with records of their own so far"), (sites, "official sites behind the records"), (len(langs), "languages to ask in")]):
        y = 1.72 + i * 1.25; text(s, 0.8, y, 1.55, 1.0, [[(str(n), 52, True, YELLOW)]], anchor=MSO_ANCHOR.MIDDLE); text(s, 2.45, y, 2.35, 1.0, [[(l, 16, False, WHITE)]], anchor=MSO_ANCHOR.MIDDLE)
    # 7 -------------------------------------------------------------- trust
    s = slide(BLACK, "Built so a family can rely on it", WHITE, notes="Be open about the limits.")
    cells = [("A source on every fact", "Each record links to its official page and shows the date we checked it"), ("It can say no", f"{off[0]} of {off[1]} off-topic questions were turned away across all languages"), ("Help first in a crisis", "Words about ending one's life always bring up Tele-MANAS, 14416"),
             ("Questions are not stored", "Phone numbers, Aadhaar numbers and emails are removed before the model sees them"), ("Weak text is held back", "Bodo, Dogri, Kashmiri, Manipuri and Santali records show in Hindi until a speaker corrects them"), ("What is not solved yet", "Most translations still need a person to check them. Search is weak in Kashmiri and Manipuri")]
    for i, (a, b) in enumerate(cells):
        x, y = 0.8 + (i % 3) * 4.0, 1.95 + (i // 3) * 2.45; last = i == 5
        box(s, x, y, 3.7, 2.15, fill=YELLOW if last else "1E1E1E", shape=ROUND, r=0.05); text(s, x + 0.28, y + 0.28, 3.15, 1.7, [[(a, 19, True, BLACK if last else YELLOW)], [(b, 14, False, BLACK if last else WHITE)]], gap=7)
    # 8 -------------------------------------------------------------- next
    s = slide(YELLOW, "Next stops", BLACK, notes="The demo page shows saved results for eight questions.")
    box(s, 0.3, 0.3, 12.733, 6.9, line=BLACK, width=5, shape=ROUND, r=0.03); box(s, 1.02, 2.15, 0.1, 3.75, fill=BLACK)
    for i, (a, b) in enumerate([("Speakers check every language", "Starting with the ones held back"), ("District detail for every state", "As Andhra Pradesh has today"), ("A trial at one hospital help desk", "With families, using the yes and no answers"), ("A phone line", "For people who cannot read")]):
        y = 1.9 + i * 1.13; box(s, 0.8, y, 0.54, 0.54, fill=WHITE, line=BLACK, width=5, shape=MSO_SHAPE.OVAL); text(s, 1.75, y - 0.02, 5.6, 1.0, [[(a, 22, True, BLACK)], [(b, 15, False, BLACK)]], gap=2)
    pic(s, "qr.png", 8.75, 1.75, 2.9, "QR code for the CareRoute demo page")
    text(s, 7.6, 4.85, 5.2, 1.5, [[("Try the demo", 22, True, BLACK)], [("samuelmorningstar23.github.io/care-route", 14, False, BLACK)], [("github.com/samuelmorningstar23/care-route", 14, False, BLACK)]], align=PP_ALIGN.CENTER, gap=5)
    if only is not None:
        ids = prs.slides._sldIdLst
        for i, el in reversed(list(enumerate(list(ids)))):
            if i != only: prs.part.drop_rel(el.rId); ids.remove(el)
    return prs


if __name__ == "__main__":
    out = ROOT / "extra" / "careroute_slides.pptx"; build().save(out); print("saved", out.name)
    if len(sys.argv) > 1:
        for i in range(8): build(i).save(Path(sys.argv[1]) / f"s{i + 1}.pptx")
