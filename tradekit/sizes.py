"""Tyre size parsing.

Metric sizes (315/80R22.5) are computed from the size string. Inch truck
sizes (12R22.5, 11.00R20) have no aspect ratio in the name, so they come
from a small table of typical catalogue dimensions.
"""
import re

# section width mm, overall diameter mm (typical catalogue values)
INCH_SIZES = {
    "11R22.5": (279, 1054),
    "12R22.5": (300, 1085),
    "13R22.5": (320, 1124),
    "11R24.5": (279, 1104),
    "10.00R20": (278, 1054),
    "11.00R20": (293, 1085),
    "12.00R20": (315, 1125),
    "12.00R24": (315, 1226),
    "7.50R16": (215, 805),
    "17.5R25": (445, 1350),
    "20.5R25": (520, 1490),
    "23.5R25": (595, 1615),
    "8.25R16": (235, 855),
}

METRIC = re.compile(r"(\d{3})\s*/\s*(\d{2})\s*Z?R\s*(\d{2}(?:\.5)?)", re.I)
INCH = re.compile(r"(\d{1,2}(?:\.\d{1,2})?)\s*R\s*(\d{2}(?:\.5)?)", re.I)


class SizeError(ValueError):
    pass


def normalize(size):
    s = size.strip().upper().replace(" ", "")
    m = METRIC.fullmatch(s)
    if m:
        return f"{m.group(1)}/{m.group(2)}R{m.group(3)}"
    m = INCH.fullmatch(s)
    if m:
        return f"{m.group(1)}R{m.group(2)}"
    raise SizeError(f"unrecognised tyre size: {size!r}")


def dimensions(size):
    """Return (section_width_mm, overall_diameter_mm)."""
    s = normalize(size)
    m = METRIC.fullmatch(s)
    if m:
        width = int(m.group(1))
        aspect = int(m.group(2)) / 100
        rim_mm = float(m.group(3)) * 25.4
        return width, round(rim_mm + 2 * width * aspect, 1)
    if s in INCH_SIZES:
        return INCH_SIZES[s]
    raise SizeError(f"no dimensions on file for {s}; add it to INCH_SIZES")


def find_sizes(text):
    """All tyre sizes mentioned in free text, normalised, in order, no dups."""
    found = []
    for m in re.finditer(r"\d{3}\s*/\s*\d{2}\s*Z?R\s*\d{2}(?:\.5)?|\b\d{1,2}(?:\.\d{1,2})?\s*R\s*\d{2}(?:\.5)?", text, re.I):
        try:
            n = normalize(m.group(0))
        except SizeError:
            continue
        if n not in found:
            found.append(n)
    return found


def _rim(size):
    s = normalize(size)
    m = METRIC.fullmatch(s) or INCH.fullmatch(s)
    return float(m.group(m.lastindex))


# Metric truck sizes in common catalogues. Dimensions are computed
# from the size string, so they are nominal, not one brand's mould.
COMMON_METRIC = [
    "215/75R17.5", "235/75R17.5", "245/70R17.5", "245/70R19.5",
    "265/70R19.5", "275/70R22.5", "275/80R22.5", "295/75R22.5",
    "295/80R22.5", "305/70R22.5", "315/60R22.5", "315/70R22.5",
    "315/80R22.5", "365/80R20", "385/55R22.5", "385/65R22.5",
    "425/65R22.5", "445/65R22.5",
]


def _candidates(rim):
    """Sizes on one rim to compare against: the inch table (catalogue
    dimensions) plus common metric sizes (computed dimensions)."""
    for s, (w, od) in INCH_SIZES.items():
        if _rim(s) == rim:
            yield s, w, od, "table"
    for s in COMMON_METRIC:
        if _rim(s) == rim:
            w, od = dimensions(s)
            yield s, w, od, "computed"


def info(size, nearest=5):
    """Dimensions of one size, plus the nearest sizes on the same rim
    by section width and overall diameter.

    Nearest by dimensions only. Two sizes can measure close and still
    differ in load index, rim width and approved fitment, so this is a
    starting point for a conversation, not a substitution ruling.
    """
    s = normalize(size)
    width, od = dimensions(s)
    rows = []
    for cand, cw, cod, source in _candidates(_rim(s)):
        if cand == s:
            continue
        rows.append({
            "size": cand,
            "width_mm": cw,
            "diameter_mm": cod,
            "width_diff_mm": cw - width,
            "diameter_diff_mm": round(cod - od, 1),
            "source": source,
            "_dist": abs(cw - width) / width + abs(cod - od) / od,
        })
    rows.sort(key=lambda r: (r["_dist"], r["size"]))
    for r in rows:
        del r["_dist"]
    return {
        "size": s,
        "system": "metric" if METRIC.fullmatch(s) else "inch",
        "rim_in": _rim(s),
        "width_mm": width,
        "diameter_mm": od,
        "nearest": rows[:nearest],
    }
