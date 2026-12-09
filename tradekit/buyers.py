"""Rank buyers for a seller profile and explain each score.

Two signals:

* rules: hard gates (category, required certificates) and soft points for
  market, size overlap, order size and price band. Every point comes with
  a reason string, so a salesperson can see why a buyer is on the list.
* BM25 over the buyer's own description, using words from the seller
  profile. It picks up things the structured fields miss ("mining",
  "fleet", "retreading").

Contacts are only passed through when they carry a public business
source. Anything marked personal, or without a source, is dropped.
"""
from .bm25 import BM25

BANDS = ["budget", "mid", "premium"]
BLOCKED_SOURCES = ("github",)


def _public_contacts(buyer):
    out = []
    for c in buyer.get("contacts", []):
        src = (c.get("source") or "").lower()
        if not src or c.get("personal") or any(b in src for b in BLOCKED_SOURCES):
            continue
        out.append(c)
    return out


def rule_score(seller, buyer):
    reasons = []
    if not set(seller["categories"]) & set(buyer["categories"]):
        return None, ["category mismatch"]
    missing = set(buyer.get("certs_required", [])) - set(seller.get("certs", []))
    if missing:
        return None, ["needs " + ", ".join(sorted(missing))]
    score = 0.0
    if buyer["country"] in seller.get("markets", []):
        score += 25
        reasons.append(f"target market ({buyer['country']})")
    want = set(buyer.get("sizes", []))
    have = set(seller.get("sizes", []))
    if want:
        overlap = len(want & have) / len(want)
        if overlap:
            score += 30 * overlap
            reasons.append(f"sizes {len(want & have)}/{len(want)} match")
    order = buyer.get("typical_order_containers")
    if order is not None:
        if order >= seller.get("moq_containers", 1):
            score += 10
            reasons.append(f"orders {order} ctr, meets MOQ")
        if order <= seller.get("capacity_containers_month", 999):
            score += 10
        else:
            reasons.append("order larger than monthly capacity")
    if buyer.get("price_band") and seller.get("price_band"):
        gap = abs(BANDS.index(buyer["price_band"]) - BANDS.index(seller["price_band"]))
        score += {0: 15, 1: 7}.get(gap, 0)
        if gap == 0:
            reasons.append(f"{buyer['price_band']} price band")
    if buyer.get("type") in ("importer", "distributor", "wholesaler"):
        score += 10
        reasons.append(buyer["type"])
    return score, reasons


def profile_query(seller):
    parts = list(seller.get("categories", [])) + list(seller.get("sizes", []))
    parts += seller.get("keywords", [])
    return " ".join(parts)


def rank(seller, buyers, mode="rules", top=10, text_weight=0.1):
    if mode not in ("rules", "bm25", "hybrid"):
        raise ValueError("mode must be rules, bm25 or hybrid")
    bm = BM25([b.get("description", "") for b in buyers])
    text = bm.scores(profile_query(seller))
    tmax = max(text) or 1.0
    rows = []
    for b, t in zip(buyers, text):
        rs, reasons = rule_score(seller, b)
        if mode == "bm25":
            s = t / tmax
        elif rs is None:
            continue
        elif mode == "rules":
            s = rs / 100
        else:
            s = (1 - text_weight) * rs / 100 + text_weight * t / tmax
        rows.append({
            "name": b["name"],
            "country": b["country"],
            "score": round(s, 3),
            "reasons": reasons if rs is not None else [],
            "contacts": _public_contacts(b),
            "_text": t,
        })
    # ties on score are broken by text relevance, then name
    rows.sort(key=lambda r: (-r["score"], -r["_text"], r["name"]))
    for r in rows:
        del r["_text"]
    return rows[:top]


def excluded(seller, buyers):
    """Buyers removed by a hard gate, with the reason."""
    out = []
    for b in buyers:
        rs, reasons = rule_score(seller, b)
        if rs is None:
            out.append((b["name"], reasons[0]))
    return out
