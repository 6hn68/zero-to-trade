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
