"""Suggest an HS code for a tyre or tube from a plain description.

The table is the 6-digit HS (2022) subheadings for headings 4011-4013,
checked against the UN Statistics Division classification pages. National
tariffs add their own 7th-10th digits, so this is a starting point for a
declaration, not a customs ruling: when in doubt, ask the broker.
"""
import re

# (code, short description, keywords that point at it)
_ENTRIES = [
    ("401110", "new pneumatic tyres, of a kind used on motor cars",
     ["car", "passenger", "suv", "sedan", "station wagon", "pcr"]),
    ("401120", "new pneumatic tyres, of a kind used on buses or lorries",
     ["truck", "bus", "lorry", "tbr", "trailer truck", "semi"]),
    ("401130", "new pneumatic tyres, of a kind used on aircraft",
     ["aircraft", "aeroplane", "airplane", "aviation"]),
    ("401140", "new pneumatic tyres, of a kind used on motorcycles",
     ["motorcycle", "motorbike", "scooter", "moped"]),
    ("401150", "new pneumatic tyres, of a kind used on bicycles",
     ["bicycle", "bike", "cycle"]),
    ("401170", "new pneumatic tyres, of a kind used on agricultural or forestry vehicles",
     ["tractor", "agricultural", "farm", "harvester", "forestry"]),
    ("401180", "new pneumatic tyres, of a kind used on construction, mining or industrial handling vehicles",
     ["construction", "mining", "excavator", "loader", "forklift", "otr",
      "off-the-road", "off road", "industrial", "dump truck"]),
    ("401190", "other new pneumatic tyres",
     ["golf cart", "atv", "lawn", "trailer", "go-kart"]),
    ("401211", "retreaded tyres, of a kind used on motor cars",
     ["retread", "retreaded", "remould", "car"]),
    ("401212", "retreaded tyres, of a kind used on buses or lorries",
     ["retread", "retreaded", "remould", "truck", "bus", "lorry"]),
    ("401219", "other retreaded tyres",
     ["retread", "retreaded", "remould"]),
    ("401220", "used pneumatic tyres",
     ["used", "second-hand", "second hand", "scrap"]),
    ("401290", "other tyres, tyre flaps and treads",
     ["flap", "tread", "solid tyre", "cushion tyre"]),
    ("401310", "inner tubes, of a kind used on motor cars",
     ["car"]),
    ("401320", "inner tubes, of a kind used on bicycles",
     ["bicycle", "bike", "cycle"]),
    ("401390", "other inner tubes",
     ["tube"]),
]

_CONDITION_WORDS = {
    "retreaded": ["retread", "retreaded", "remould"],
    "used": ["used", "second-hand", "second hand", "scrap"],
    "tube": ["inner tube", "tube"],
    "flap": ["flap"],
    "new": ["new"],
}


def _words(text):
    return set(re.findall(r"[a-z0-9]+(?:-[a-z0-9]+)?", text.lower()))


def _condition(text):
    low = text.lower()
    for name, words in _CONDITION_WORDS.items():
        if any(w in low for w in words):
            return name
    return "new"


def _score(text, keywords):
    low = text.lower()
    return sum(1 for k in keywords
               if re.search(r"(?<![a-z])" + re.escape(k) + r"(?![a-z])", low))


def suggest(description):
    """Return ranked HS suggestions for a product description.

    Each result: {"code", "description", "confidence", "why"}.
    Confidence is "high" when two keywords match, or when the condition
    (new / retreaded / used / tube) is stated and a vehicle keyword matches;
    a single unmatched keyword is "check". An empty description, or one
    with no tyre word at all, returns [].
    """
    low = description.lower()
    if not any(w in low for w in ("tyre", "tire", "tube", "flap", "tread")):
        return []
    cond = _condition(description)
    explicit = any(w in low for words in _CONDITION_WORDS.values() for w in words)
    out = []
    for code, desc, keywords in _ENTRIES:
        n = _score(description, keywords)
        if n == 0:
            continue
        if cond == "retreaded" and not code.startswith("4012"):
            continue
        if cond == "used" and code != "401220":
            continue
        if cond == "tube" and not code.startswith("4013"):
            continue
        if cond == "flap" and code != "401290":
            continue
        if cond == "new" and code.startswith(("4012", "4013")):
            continue
        matched = [k for k in keywords
                   if re.search(r"(?<![a-z])" + re.escape(k) + r"(?![a-z])", low)]
        why = "keywords: " + ", ".join(matched)
        out.append((n, {"code": code, "description": desc,
                        "confidence": "high" if n >= 2 or (explicit and n >= 1)
                        else "check", "why": why}))
    out.sort(key=lambda t: (-t[0], t[1]["confidence"] != "high", t[1]["code"]))
    return [r for _, r in out[:3]]


def list_all():
    """The full table as (code, description) pairs."""
    return [(code, desc) for code, desc, _ in _ENTRIES]
