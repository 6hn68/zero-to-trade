"""EXW -> FOB -> CFR -> CIF, and the reverse: what a counter-offer leaves you.

All money is in one currency (whatever you feed in). Costs that are per
shipment are spread over the quantity. CIF insurance follows the usual
practice of insuring 110% of the CIF value:

    CIF = CFR / (1 - 1.1 * rate)
"""

TERMS = ("EXW", "FOB", "CFR", "CIF")


def ladder(exw_unit, qty, inland_total=0.0, port_total=0.0,
           freight_total=0.0, insurance_rate=0.0, insured_pct=1.1):
    if qty <= 0:
        raise ValueError("qty must be positive")
    for name, v in (("exw_unit", exw_unit), ("inland_total", inland_total),
                    ("port_total", port_total),
                    ("freight_total", freight_total)):
        if v < 0:
            raise ValueError(f"{name} must not be negative")
    if not 0 <= insurance_rate < 0.1:
        raise ValueError("insurance_rate looks wrong (expected e.g. 0.003)")
    fob = exw_unit + (inland_total + port_total) / qty
    cfr = fob + freight_total / qty
    cif = cfr / (1 - insured_pct * insurance_rate)
    return {
        "EXW": round(exw_unit, 2),
        "FOB": round(fob, 2),
        "CFR": round(cfr, 2),
        "CIF": round(cif, 2),
        "insurance_unit": round(cif - cfr, 2),
    }


def counter(offer_unit, term, unit_cost, qty, inland_total=0.0,
            port_total=0.0, freight_total=0.0, insurance_rate=0.0,
            insured_pct=1.1):
    """Profit per unit and in total if we accept `offer_unit` at `term`."""
    term = term.upper()
    if qty <= 0:
        raise ValueError("qty must be positive")
    if offer_unit < 0 or unit_cost < 0:
        raise ValueError("offer and cost must not be negative")
    if term not in TERMS:
        raise ValueError(f"term must be one of {', '.join(TERMS)}")
    per_unit = 0.0
    if term in ("FOB", "CFR", "CIF"):
        per_unit += (inland_total + port_total) / qty
    if term in ("CFR", "CIF"):
        per_unit += freight_total / qty
    insurance = offer_unit * insured_pct * insurance_rate if term == "CIF" else 0.0
    profit = offer_unit - per_unit - insurance - unit_cost
    return {
        "term": term,
        "offer_unit": offer_unit,
        "logistics_unit": round(per_unit + insurance, 2),
        "profit_unit": round(profit, 2),
        "profit_total": round(profit * qty, 2),
        "margin_pct": round(100 * profit / offer_unit, 1) if offer_unit else None,
    }
