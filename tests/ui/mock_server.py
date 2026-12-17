"""Mock CareRoute API for interface checks only. Port 8012.

TEST FIXTURES. Every record here is a labelled fixture (id starts with "fx-",
source name starts with "Test fixture"). Nothing here is real data and none of it
is used by the product: the product only calls relative /api paths, and the dev
proxy points at API_PORT (default 8010). Point it here with API_PORT=8012.

Trigger words in the question choose a state to show:
  "pizza" or "cricket" -> no close match      "offline" -> model unavailable (503)
  "recorded"           -> recorded result     "slow"    -> 3 second wait
  six or more digits   -> personal details removed
"""
import json, os, random, re, sys, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs

HERE = os.path.dirname(os.path.abspath(__file__))
NEEDS = json.load(open(os.path.join(HERE, "..", "..", "data", "needs.json"), encoding="utf-8"))
SRC = "https://example.org/fixture/"


def rec(id, stop, rtype, state, needs, title, gives, summary, carry=None, phone=None, districts=None, tr=None, caveat=None, related=None):
    return {
        "id": id, "stop": stop, "record_type": rtype, "scheme_name": "Fixture scheme", "state": state,
        "districts": districts or ["all"], "needs": needs, "service_tags": ["fixture"],
        "title": title, "summary": summary, "gives": gives,
        "who": {"en": "Meant for families named on the fixture page.", "te": "ఫిక్స్చర్ పేజీలో పేర్కొన్న కుటుంబాల కోసం.", "hi": "फ़िक्स्चर पेज पर बताए गए परिवारों के लिए."},
        "steps": {"en": ["Ask at the hospital desk.", "Show the family card."], "te": ["ఆసుపత్రి కౌంటర్‌లో అడగండి.", "కుటుంబ కార్డు చూపించండి."], "hi": ["अस्पताल के काउंटर पर पूछें.", "परिवार का कार्ड दिखाएँ."]},
        "carry": carry or {"en": [], "te": [], "hi": []},
        "caveat": caveat or {"en": "Fixture caveat: ask the hospital desk if it is in the network.", "te": "ఈ ఆసుపత్రి నెట్‌వర్క్‌లో ఉందో కౌంటర్‌లో అడగండి.", "hi": "काउंटर पर पूछें कि यह अस्पताल नेटवर्क में है या नहीं."},
        "contact": {"phone": phone, "url": None},
        "source": {"name": "Test fixture, not an official page", "url": SRC + id, "published": None, "language": "en"},
        "checked_on": "2026-12-17", "related_ids": related or [],
        "translation_status": tr or {"te": "drafted", "hi": "drafted"},
        "_fixture": True,
    }


def L(en, te, hi):
    return {"en": en, "te": te, "hi": hi}


R = [
    rec("fx-ap-dialysis-pension", "pay", "cash_support", "AP", ["dialysis", "kidney"],
        L("Monthly pension for people on dialysis", "డయాలసిస్ చేయించుకునేవారికి నెలవారీ పింఛను", "डायलिसिस वालों के लिए हर महीने पेंशन"),
        L("₹10,000 a month", "నెలకు ₹10,000", "हर महीने ₹10,000"),
        L("Fixture text. A monthly pension for people who need regular dialysis.", "ఫిక్స్చర్ పాఠ్యం. తరచూ డయాలసిస్ అవసరమయ్యేవారికి నెలవారీ పింఛను.", "फ़िक्स्चर पाठ. नियमित डायलिसिस वालों के लिए हर महीने पेंशन."),
        related=["fx-ap-dialysis-docs", "fx-ap-104"]),
    rec("fx-in-pmjay", "pay", "coverage", "IN", ["surgery", "dialysis", "cancer"],
        L("Hospital cover for poorer families", "పేద కుటుంబాలకు ఆసుపత్రి ఖర్చు బీమా", "ग़रीब परिवारों के लिए अस्पताल खर्च का बीमा"),
        L("₹5 lakh a year per family", "కుటుంబానికి ఏడాదికి ₹5 లక్షలు", "हर परिवार को साल में ₹5 लाख"),
        L("Fixture text. Pays for listed treatments in network hospitals.", "ఫిక్స్చర్ పాఠ్యం. నెట్‌వర్క్ ఆసుపత్రుల్లో చికిత్సకి చెల్లిస్తుంది.", "फ़िक्स्चर पाठ. नेटवर्क अस्पतालों में तय इलाज का खर्च देता है."),
        tr={"te": "checked", "hi": "checked"}),
    rec("fx-in-pmndp", "go", "service", "IN", ["dialysis"],
        L("Free dialysis at district hospitals", "జిల్లా ఆసుపత్రుల్లో ఉచిత డయాలసిస్", "ज़िला अस्पतालों में मुफ़्त डायलिसिस"),
        L("Free dialysis sessions", "ఉచిత డయాలసిస్", "मुफ़्त डायलिसिस"),
        L("Fixture text. Dialysis units in district hospitals.", "ఫిక్స్చర్ పాఠ్యం. జిల్లా ఆసుపత్రుల్లో డయాలసిస్ యూనిట్లు.", "फ़िक्स्चर पाठ. ज़िला अस्पतालों में डायलिसिस यूनिट."),
        related=["fx-ap-dialysis-docs"]),
    rec("fx-ap-guntur-dialysis", "go", "facility", "AP", ["dialysis"],
        L("Dialysis unit, Government General Hospital, Guntur", "డయాలసిస్ యూనిట్, ప్రభుత్వ సర్వజన ఆసుపత్రి, గుంటూరు", "डायलिसिस यूनिट, सरकारी जनरल अस्पताल, गुंटूर"),
        L("", "", ""), L("Fixture text. A government dialysis unit.", "ఫిక్స్చర్ పాఠ్యం. ప్రభుత్వ డయాలసిస్ యూనిట్.", "फ़िक्स्चर पाठ. सरकारी डायलिसिस यूनिट."),
        districts=["Guntur"]),
    rec("fx-ap-dialysis-docs", "carry", "documents", "AP", ["dialysis", "any"],
        L("Papers to carry for dialysis support", "డయాలసిస్ సాయానికి తీసుకెళ్ళాల్సిన పత్రాలు", "डायलिसिस मदद के लिए ज़रूरी काग़ज़"),
        L("", "", ""), L("Fixture text. Documents named on the fixture page.", "ఫిక్స్చర్ పాఠ్యం. ఫిక్స్చర్ పేజీలో ఉన్న పత్రాలు.", "फ़िक्स्चर पाठ. फ़िक्स्चर पेज पर बताए काग़ज़."),
        carry={"en": ["Aadhaar card", "Rice card", "Doctor's letter for dialysis"], "te": ["ఆధార్ కార్డు", "రేషన్ కార్డు", "డయాలసిస్ కోసం డాక్టర్ లేఖ"], "hi": ["आधार कार्ड", "राशन कार्ड", "डायलिसिस के लिए डॉक्टर की चिट्ठी"]}),
    rec("fx-ap-104", "call", "helpline", "AP", ["any"],
        L("Health helpline 104", "ఆరోగ్య హెల్ప్‌లైన్ 104", "स्वास्थ्य हेल्पलाइन 104"),
        L("", "", ""), L("Fixture text. Health information line.", "ఫిక్స్చర్ పాఠ్యం. ఆరోగ్య సమాచార లైన్.", "फ़िक्स्चर पाठ. स्वास्थ्य जानकारी लाइन."), phone="104"),
    rec("fx-in-cancer-fund", "pay", "cash_support", "IN", ["cancer"],
        L("One-time help with cancer treatment costs", "", ""),
        L("Up to ₹15 lakh, one time", "", ""), L("Fixture text in English only. No Telugu or Hindi yet.", "", ""), tr={"te": "missing", "hi": "missing"}),
    rec("fx-ap-cancer-centre", "go", "facility", "AP", ["cancer"],
        L("Cancer care block, fixture hospital", "క్యాన్సర్ చికిత్స విభాగం, ఫిక్స్చర్ ఆసుపత్రి", "कैंसर इलाज विभाग, फ़िक्स्चर अस्पताल"),
        L("", "", ""), L("Fixture text. A cancer care block.", "ఫిక్స్చర్ పాఠ్యం.", "फ़िक्स्चर पाठ."), districts=["Krishna"]),
    rec("fx-ap-pregnancy", "pay", "cash_support", "AP", ["pregnancy"],
        L("Cash help for a hospital birth", "ఆసుపత్రిలో కాన్పుకి నగదు సాయం", "अस्पताल में प्रसव के लिए नक़द मदद"),
        L("₹1,000 after a hospital birth", "ఆసుపత్రి కాన్పు తర్వాత ₹1,000", "अस्पताल में प्रसव के बाद ₹1,000"),
        L("Fixture text. Paid after a birth in a hospital.", "ఫిక్స్చర్ పాఠ్యం.", "फ़िक्स्चर पाठ."), tr={"te": "checked", "hi": "drafted"}),
    rec("fx-in-medicines", "go", "service", "IN", ["medicines"],
        L("Low-cost medicine shops", "తక్కువ ధర మందుల షాపులు", "सस्ती दवा की दुकानें"),
        L("Generic medicines at lower prices", "తక్కువ ధరకే జనరిక్ మందులు", "कम दाम पर जेनेरिक दवाएँ"),
        L("Fixture text. Shops that sell generic medicines.", "ఫిక్స్చర్ పాఠ్యం.", "फ़िक्स्चर पाठ.")),
    rec("fx-ap-ambulance", "call", "helpline", "AP", ["emergency", "any"],
        L("Ambulance 108", "అంబులెన్స్ 108", "एम्बुलेंस 108"), L("", "", ""),
        L("Fixture text. Free ambulance line.", "ఫిక్స్చర్ పాఠ్యం.", "फ़िक्स्चर पाठ."), phone="108"),
]
# All-India fixtures: a few fixture strings per language so every script and
# both directions can be checked. India-wide records carry many languages; state records carry
# the state's language, Hindi and English. Some fields are left out on purpose to show fallback.
FX = {
    "fx-in-pmjay": {
        "ta": ("ஏழைக் குடும்பங்களுக்கு மருத்துவமனைச் செலவுக் காப்பீடு", "ஒரு குடும்பத்துக்கு ஆண்டுக்கு ₹5 லட்சம்", "சோதனை உரை. வலையமைப்பு மருத்துவமனைகளில் சிகிச்சைக்குச் செலுத்தும்."),
        "bn": ("দরিদ্র পরিবারের জন্য হাসপাতালের খরচের বিমা", "পরিবার প্রতি বছরে ₹৫ লাখ", "পরীক্ষার লেখা। নেটওয়ার্ক হাসপাতালে চিকিৎসার খরচ দেয়।"),
        "ur": ("غریب خاندانوں کے لیے اسپتال کے خرچ کا بیمہ", "ہر خاندان کو سال میں ₹5 لاکھ", "جانچ کا متن۔ نیٹ ورک اسپتالوں میں علاج کا خرچ دیتا ہے۔"),
        "sat": ("ᱠᱟᱝᱜᱟᱞ ᱜᱷᱟᱨᱚᱧᱡᱽ ᱞᱟᱹᱜᱤᱫ ᱦᱟᱥᱯᱟᱛᱟᱞ ᱠᱷᱚᱨᱚᱪ ᱵᱤᱢᱟ", "ᱢᱤᱫ ᱜᱷᱟᱨᱚᱧᱡᱽ ᱞᱟᱹᱜᱤᱫ ᱥᱮᱨᱢᱟ ᱨᱮ ₹5 ᱞᱟᱠᱷ", "ᱯᱚᱨᱚᱠᱷᱟ ᱚᱞ᱾"),
        "mni": ("ꯂꯥꯏꯔꯕ ꯏꯃꯨꯡꯁꯤꯡꯒꯤꯗꯃꯛ ꯍꯣꯁꯄꯤꯇꯦꯜ ꯈꯔꯆ ꯏꯟꯁꯨꯔꯦꯟꯁ", "ꯏꯃꯨꯡ ꯈꯗꯥꯏꯗꯥ ꯆꯍꯤ ꯈꯗꯥꯏꯗꯥ ₹5 ꯂꯥꯈ", "ꯇꯦꯁ꯭ꯠ ꯇꯦꯛꯁ꯭ꯠ꯫"),
    },
    "fx-in-pmndp": {
        "ta": ("மாவட்ட மருத்துவமனைகளில் இலவச டயாலிசிஸ்", "இலவச டயாலிசிஸ்", "சோதனை உரை. மாவட்ட மருத்துவமனைகளில் டயாலிசிஸ் பிரிவுகள்."),
        "ur": ("ضلع اسپتالوں میں مفت ڈائلیسس", "مفت ڈائلیسس", "جانچ کا متن۔ ضلع اسپتالوں میں ڈائلیسس یونٹ۔"),
        "bn": ("জেলা হাসপাতালে বিনামূল্যে ডায়ালাইসিস", "বিনামূল্যে ডায়ালাইসিস", "পরীক্ষার লেখা। জেলা হাসপাতালে ডায়ালাইসিস ইউনিট।"),
    },
}
for rid, langs in FX.items():
    r0 = next(x for x in R if x["id"] == rid)
    for code, (title, gives, summary) in langs.items():
        r0["title"][code] = title; r0["gives"][code] = gives; r0["summary"][code] = summary
        r0["translation_status"][code] = "drafted"
R.append(rec("fx-tn-dialysis", "pay", "scheme", "TN", ["dialysis", "kidney"],
    {"en": "Tamil Nadu fixture: dialysis help in government hospitals", "hi": "तमिलनाडु फ़िक्स्चर: सरकारी अस्पतालों में डायलिसिस मदद", "ta": "தமிழ்நாடு சோதனை: அரசு மருத்துவமனைகளில் டயாலிசிஸ் உதவி"},
    {"en": "Free sessions", "hi": "मुफ़्त सत्र", "ta": "இலவச அமர்வுகள்"},
    {"en": "Fixture text for a Tamil Nadu record.", "hi": "तमिलनाडु रिकॉर्ड के लिए फ़िक्स्चर पाठ.", "ta": "தமிழ்நாடு பதிவுக்கான சோதனை உரை."},
    tr={"hi": "drafted", "ta": "drafted"}))
BY_ID = {r["id"]: r for r in R}
LANG_TABLE = [("as", "অসমীয়া", "ltr"), ("bn", "বাংলা", "ltr"), ("brx", "बड़ो", "ltr"), ("doi", "डोगरी", "ltr"), ("en", "English", "ltr"),
              ("gu", "ગુજરાતી", "ltr"), ("hi", "हिन्दी", "ltr"), ("kn", "ಕನ್ನಡ", "ltr"), ("ks", "کٲشُر", "rtl"), ("kok", "कोंकणी", "ltr"),
              ("mai", "मैथिली", "ltr"), ("ml", "മലയാളം", "ltr"), ("mni", "ꯃꯩꯇꯩꯂꯣꯟ", "ltr"), ("mr", "मराठी", "ltr"), ("ne", "नेपाली", "ltr"),
              ("or", "ଓଡ଼ିଆ", "ltr"), ("pa", "ਪੰਜਾਬੀ", "ltr"), ("sa", "संस्कृतम्", "ltr"), ("sat", "ᱥᱟᱱᱛᱟᱲᱤ", "ltr"), ("sd", "सिन्धी", "ltr"),
              ("ta", "தமிழ்", "ltr"), ("te", "తెలుగు", "ltr"), ("ur", "اردو", "rtl")]

META = {
    "states": [{"id": "AP", "language": "te", "name": L("Andhra Pradesh", "ఆంధ్రప్రదేశ్", "आंध्र प्रदेश"),
                "districts": [{"id": d, "name": {"en": d}} for d in ["Guntur", "Krishna", "Visakhapatnam", "Chittoor", "Kurnool"]]},
               {"id": "TN", "language": "ta", "name": {"en": "Tamil Nadu", "hi": "तमिलनाडु", "ta": "தமிழ்நாடு", "te": "తమిళనాడు", "bn": "তামিলনাড়ু", "ur": "تمل ناڈو"}, "districts": []},
               {"id": "WB", "language": "bn", "name": {"en": "West Bengal", "hi": "पश्चिम बंगाल", "bn": "পশ্চিমবঙ্গ", "te": "పశ్చిమ బెంగాల్", "ta": "மேற்கு வங்காளம்", "ur": "مغربی بنگال"}, "districts": []},
               {"id": "JK", "language": "ur", "name": {"en": "Jammu and Kashmir", "hi": "जम्मू और कश्मीर", "ur": "جموں و کشمیر", "ks": "جۆم تہٕ کٲشِر"}, "districts": []},
               {"id": "MN", "language": "mni", "name": {"en": "Manipur", "hi": "मणिपुर", "mni": "ꯃꯅꯤꯄꯨꯔ"}, "districts": []},
               {"id": "JH", "language": "hi", "name": {"en": "Jharkhand", "hi": "झारखंड", "sat": "ᱡᱷᱟᱨᱠᱷᱚᱸᱰ"}, "districts": []},
               {"id": "AN", "language": "hi", "name": {"en": "Andaman and Nicobar Islands", "hi": "अंडमान और निकोबार द्वीपसमूह", "ta": "அந்தமான் நிக்கோபார் தீவுகள்", "bn": "আন্দামান ও নিকোবর দ্বীপপুঞ্জ"}, "districts": []}],
    "needs": NEEDS, "stops": ["pay", "go", "carry", "call"],
    "record_types": ["scheme", "coverage", "cash_support", "service", "facility", "documents", "helpline"],
    "languages": [{"code": c, "name": n, "dir": d} for c, n, d in LANG_TABLE],
    "examples": [
        {"text": "My mother needs dialysis. We live in a small town in Andhra Pradesh and cannot afford repeated travel. What government support or nearby services should we check?", "lang": "en", "state": "AP"},
        {"text": "మా నాన్నకి క్యాన్సర్ చికిత్స ఖర్చు ఎవరు భరిస్తారు?", "lang": "te", "state": "AP"},
        {"text": "मेरी पत्नी गर्भवती है, अस्पताल में प्रसव के लिए कोई मदद मिलती है?", "lang": "hi"},
        {"text": "Where can I buy cheap medicines for my father?", "lang": "en"},
        {"text": "అమ్మకి డయాలసిస్ కోసం ఏ పత్రాలు తీసుకెళ్ళాలి?", "lang": "te", "state": "AP"},
        {"text": "डायलिसिस के लिए किसे फ़ोन करें?", "lang": "hi"},
        {"text": "அம்மாவுக்கு டயாலிசிஸ் தேவை, எங்கே போவது?", "lang": "ta", "state": "TN"},
        {"text": "বাবার ক্যান্সারের চিকিৎসার খরচ কে দেবে?", "lang": "bn", "state": "WB"},
        {"text": "میری ماں کو ڈائلیسس کی ضرورت ہے۔ کہاں جائیں؟", "lang": "ur", "state": "JK"},
        {"text": "ᱟᱭᱳ ᱞᱟᱹᱜᱤᱫ ᱰᱟᱭᱟᱞᱟᱭᱥᱤᱥ ᱞᱟᱹᱠᱛᱤ ᱠᱟᱱᱟ", "lang": "sat", "state": "JH"},
        {"text": "ꯏꯃꯥꯒꯤꯗꯃꯛ ꯗꯥꯏꯂꯥꯏꯁꯤꯁ ꯃꯊꯧ ꯇꯥꯏ", "lang": "mni", "state": "MN"},
    ],
    "dataset": {"records": len(R), "sources": 8, "by_state": {"AP": 8, "IN": 3, "TN": 1, "WB": 0, "JK": 0, "MN": 0, "JH": 0, "AN": 0}, "by_type": {}, "checked_on": "2026-12-17", "fixture": True},
}


def hit(r, s, via="match", linked_from=None):
    return {"id": r["id"], "score": s, "via": via, "linked_from": linked_from, "record": r}


def search(body):
    q = str(body.get("query") or "").strip()
    if len(q) < 2:
        return 422, {"error": {"code": "bad_query", "message": "Type a few words about the need."}}
    low = q.lower()
    if "offline" in low:
        return 503, {"error": {"code": "model_unavailable", "message": "Search is not connected right now. The record list still works."}}
    if "slow" in low:
        time.sleep(3)
    removed = bool(re.search(r"\d{6,}", q))
    state, district = body.get("state") or "IN", body.get("district")
    pool = [r for r in R if r["state"] in ("IN", state) and (not district or "all" in r["districts"] or district in r["districts"])]
    if body.get("stops"): pool = [r for r in pool if r["stop"] in body["stops"]]
    if body.get("record_types"): pool = [r for r in pool if r["record_type"] in body["record_types"]]
    need = body.get("need")
    if not need:
        need = "cancer" if re.search(r"cancer|క్యాన్సర్|कैंसर", low) else "pregnancy" if re.search(r"pregnan|గర్భ|गर्भ|प्रसव", low) else "medicines" if re.search(r"medicine|मंदु|दवा|మందు", low) else "dialysis"
    if need: pool = [r for r in pool if need in r["needs"] or "any" in r["needs"]] or pool
    rnd = random.Random(q)
    scored = sorted(((round(0.74 - i * 0.045 - rnd.random() * 0.01, 4), r) for i, r in enumerate(pool)), key=lambda x: -x[0])
    nl = next((n for n in NEEDS if n["id"] == need), NEEDS[0])
    base = {"query_id": "fx-" + str(rnd.randint(1000, 9999)), "mode": "live", "recorded_at": None, "need": {"id": nl["id"], "label": nl["label"]},
            "cutoff": 0.42, "removed_personal_details": removed, "timing_ms": {"model": 0, "rank": 1}, "fixture": True}
    if re.search(r"pizza|cricket", low):
        near = [{"rank": i + 1, "id": r["id"], "score": round(0.31 - i * 0.03, 4), "record": r} for i, r in enumerate(R[:3])]
        return 200, {**base, "match": "none", "need": None, "route": [{"stop": s, "records": []} for s in ("pay", "go", "carry", "call")], "results": [], "nearest": near}
    if "recorded" in low:
        base.update(mode="recorded", recorded_at="2026-12-17T20:20:00+05:30")
    route = []
    for s in ("pay", "go", "carry", "call"):
        items = [hit(r, sc) for sc, r in scored if r["stop"] == s][:2]
        if not items:
            for sc, r in scored:
                for rid in r["related_ids"]:
                    x = BY_ID.get(rid)
                    if x and x["stop"] == s and not items:
                        items = [hit(x, None, "linked", r["id"])]
        route.append({"stop": s, "records": items})
    results = [{"rank": i + 1, "id": r["id"], "score": sc, "record": r} for i, (sc, r) in enumerate(scored[: int(body.get("top_k") or 5)])]
    return 200, {**base, "match": "found", "route": route, "results": results, "nearest": []}


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def send(self, code, obj=None):
        self.send_response(code)
        if obj is None:
            self.end_headers(); return
        b = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers(); self.wfile.write(b)

    def do_GET(self):
        u = urlparse(self.path); q = {k: v[0] for k, v in parse_qs(u.query).items()}
        if u.path == "/api/health":
            return self.send(200, {"ok": True, "model": {"model": "fixture (mock server)", "mode": "fixture", "dimensions": 2048}, "model_ready": True, "vectors_ready": True, "vectors_stale": False, "records": len(R)})
        if u.path == "/api/meta":
            return self.send(200, META)
        if u.path == "/api/evaluation":
            if os.environ.get("MOCK_EVAL"):
                lang_rows = {g: {"n_scored": n, "top1": t1, "hit_at_3": h3} for g, n, t1, h3 in
                             [("all", 40, 0.5, 0.7), ("en", 10, 0.6, 0.8), ("te", 8, 0.5, 0.75), ("hi", 8, 0.5, 0.62), ("ta", 6, 0.33, 0.5), ("ur", 4, 0.25, 0.5)]}
                return self.send(200, {"fixture": True, "test_size": {"total": 40}, "systems": {"careroute": lang_rows, "bm25_en": {"all": {"top1": 0.3}, "en": {"top1": 0.5}}}})
            return self.send(404, {"error": "evaluation/results.json not found"})
        if u.path == "/api/records":
            rows = R
            if q.get("state") == "IN": rows = [r for r in rows if r["state"] == "IN"]
            elif q.get("state"): rows = [r for r in rows if r["state"] in ("IN", q["state"])]
            if q.get("district"): rows = [r for r in rows if "all" in r["districts"] or q["district"] in r["districts"]]
            if q.get("need"): rows = [r for r in rows if q["need"] in r["needs"]]
            if q.get("stop"): rows = [r for r in rows if r["stop"] == q["stop"]]
            if q.get("type"): rows = [r for r in rows if r["record_type"] == q["type"]]
            if q.get("q"):
                t = q["q"].lower(); rows = [r for r in rows if t in json.dumps(r, ensure_ascii=False).lower()]
            return self.send(200, rows)
        if u.path.startswith("/api/records/"):
            rid = u.path.rsplit("/", 1)[1]
            r = BY_ID.get(rid)
            if not r:
                return self.send(404, {"error": {"code": "not_found", "message": "No record with that id."}})
            return self.send(200, {"record": r, "related": [BY_ID[x] for x in r["related_ids"] if x in BY_ID]})
        self.send(404, {"error": {"code": "not_found", "message": "Unknown path."}})

    def do_POST(self):
        n = int(self.headers.get("Content-Length") or 0)
        try:
            body = json.loads(self.rfile.read(n) or b"{}")
        except Exception:
            return self.send(422, {"error": {"code": "bad_query", "message": "Send JSON."}})
        if self.path == "/api/search":
            code, obj = search(body); return self.send(code, obj)
        if self.path == "/api/feedback":
            return self.send(204)
        self.send(404, {"error": {"code": "not_found", "message": "Unknown path."}})


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8012
    print(f"mock fixture API on 127.0.0.1:{port}", flush=True)
    ThreadingHTTPServer(("127.0.0.1", port), H).serve_forever()
