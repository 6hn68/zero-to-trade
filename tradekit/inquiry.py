"""Pull the deal facts out of a buyer's inquiry and say what is missing.

Regex only, on purpose: it runs offline, it is predictable, and every
value it returns can be pointed at in the original text. The score is a
rough "how quotable is this" number, not a probability.
"""
import re

from .sizes import find_sizes

PORTS = [
    "Mombasa", "Dar es Salaam", "Lagos", "Apapa", "Tema", "Lome", "Cotonou",
    "Abidjan", "Dakar", "Douala", "Durban", "Maputo", "Djibouti", "Port Sudan",
    "Jebel Ali", "Dubai", "Dammam", "Jeddah", "Sohar", "Umm Qasr", "Aqaba",
    "Bandar Abbas", "Karachi", "Chittagong", "Colombo", "Callao", "Guayaquil",
    "Buenaventura", "Santos", "Manzanillo", "Iquique", "Valparaiso",
    "Puerto Cortes", "Kingston", "Freetown", "Monrovia", "Conakry", "Luanda",
    "Walvis Bay", "Beira", "Alexandria", "Tripoli", "Misrata", "Casablanca",
]
INCOTERMS = ["EXW", "FCA", "FOB", "CFR", "CNF", "C&F", "CIF", "DAP", "DDP"]

_QTY = re.compile(
    r"(?P<n>\d+|one|two|three|four|five)\s*(?:x\s*)?"
    r"(?P<unit>(?:20|40)\s*'?\s*(?:ft\s*|feet\s*)?(?:GP|HC|HQ|DC)?\s*(?:containers?|ctns?)|"
    r"(?:20|40)\s*'?\s*(?:GP|HC|HQ)|containers?|pcs|pieces|units|tyres|tires)",
    re.I)
_WORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5}
_PAY = [
    (r"\bL\s*/?\s*C\b(?=\s*(?:at|\d|$|,|\.))|\bL/C\b|letter of credit", "L/C"),
    (r"\bD\s*/\s*P\b", "D/P"),
    (r"\bCAD\b|cash against documents", "CAD"),
    (r"\d{1,2}\s*%\s*(?:deposit|advance)", "T/T deposit"),
    (r"\bT\s*/?\s*T\b|telegraphic|bank transfer|wire transfer", "T/T"),
    (r"western union", "Western Union"),
]
_LEAD = re.compile(r"(?:within|in|before)\s+(\d{1,3})\s*(days|weeks|months)|"
                   r"(?:delivery|shipment|ship)\s+(?:in|by|before)\s+"
                   r"(january|february|march|april|may|june|july|august|"
                   r"september|october|november|december)", re.I)

WEIGHTS = {"sizes": 30, "quantity": 25, "port": 15, "incoterm": 15,
           "payment": 10, "lead_time": 5}

QUESTIONS = {
    "sizes": "Which sizes do you need (e.g. 315/80R22.5, 12R22.5), and any load index or pattern preference?",
    "quantity": "How many pieces per size, or how many containers in total?",
    "port": "Which destination port should we quote to?",
    "incoterm": "Do you want the price FOB China or CIF/CFR to your port?",
    "payment": "What payment terms do you normally use (for example 30% T/T deposit, balance against B/L copy)?",
    "lead_time": "When do you need the goods shipped?",
}


def _container_qty(n, unit):
    u = re.sub(r"\s|'", "", unit.upper())
    if u.startswith("20"):
        return f"{n}x20GP"
    if u.startswith("40"):
        return f"{n}x40HQ" if ("HQ" in u or "HC" in u) else f"{n}x40GP"
    if u.startswith("CONTAINER"):
        return f"{n}x container"
    return f"{n} pcs"


def extract(text):
    out = {}
    sizes = find_sizes(text)
    if sizes:
        out["sizes"] = sizes
    qty = []
    for m in _QTY.finditer(text):
        n = m.group("n").lower()
        n = _WORDS.get(n, n)
        # skip numbers that are really part of a tyre size like "22.5 tires"
        before = text[max(0, m.start() - 2):m.start()]
        if before.endswith(("R", "/", ".")):
            continue
        v = _container_qty(int(n), m.group("unit"))
        if v not in qty:
            qty.append(v)
    if qty:
        out["quantity"] = qty
    low = text.lower()
    for p in PORTS:
        if re.search(r"\b" + re.escape(p.lower()) + r"\b", low):
            out["port"] = p
            break
    for t in INCOTERMS:
        if re.search(r"(?<![A-Za-z])" + re.escape(t) + r"(?![A-Za-z])", text, re.I if t != "CNF" else 0):
            out["incoterm"] = {"CNF": "CFR", "C&F": "CFR"}.get(t.upper(), t.upper())
            break
    for pat, label in _PAY:
        if re.search(pat, text, re.I):
            out["payment"] = label
            break
    m = _LEAD.search(text)
    if m:
        out["lead_time"] = m.group(0).strip()
    return out


def check(text):
    fields = extract(text)
    missing = [k for k in WEIGHTS if k not in fields]
    score = sum(w for k, w in WEIGHTS.items() if k in fields)
    return {
        "score": score,
        "fields": fields,
        "missing": missing,
        "follow_up": [QUESTIONS[k] for k in missing],
    }


def reply_draft(text, name="there"):
    r = check(text)
    if not r["missing"]:
        return None
    lines = [f"Hi {name},", "",
             "Thanks for the inquiry. To get you an exact price I need a few details:"]
    lines += [f"{i}. {q}" for i, q in enumerate(r["follow_up"], 1)]
    lines += ["", "Once I have these I can send the quotation the same day."]
    return "\n".join(lines)
