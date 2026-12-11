"""Command line: python -m tradekit <command> ..."""
import argparse
import json
import sys

from . import buyers, hs, inquiry, load, pi, quote


def _json(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def cmd_match(a):
    seller = _json(a.profile)
    data = _json(a.buyers)
    rows = buyers.rank(seller, data, mode=a.mode, top=a.top)
    if a.json:
        print(json.dumps(rows, indent=2, ensure_ascii=False))
        return
    for i, r in enumerate(rows, 1):
        print(f"{i:>2}. {r['score']:.3f}  {r['name']} ({r['country']})")
        if r["reasons"]:
            print("      " + "; ".join(r["reasons"]))
        for c in r["contacts"]:
            print(f"      {c['type']}: {c['value']}  [{c['source']}]")
    gone = buyers.excluded(seller, data)
    if gone and a.mode != "bm25":
        print(f"\n{len(gone)} filtered out: " +
              ", ".join(f"{n} ({why})" for n, why in gone[:5]) +
              (" ..." if len(gone) > 5 else ""))


def cmd_inquiry(a):
    text = open(a.file, encoding="utf-8").read() if a.file else sys.stdin.read()
    r = inquiry.check(text)
    if a.json:
        print(json.dumps(r, indent=2, ensure_ascii=False))
        return
    print(f"score {r['score']}/100")
    for k, v in r["fields"].items():
        print(f"  {k:<10} {', '.join(v) if isinstance(v, list) else v}")
    if r["missing"]:
        print("missing: " + ", ".join(r["missing"]))
        print("\n" + inquiry.reply_draft(text))


def _costs(a):
    return dict(inland_total=a.inland, port_total=a.port_fees,
                freight_total=a.freight, insurance_rate=a.insurance)


def cmd_quote(a):
    if a.offer is not None:
        r = quote.counter(a.offer, a.term, a.cost, a.qty, **_costs(a))
        print(f"offer {r['offer_unit']} {r['term']}: logistics {r['logistics_unit']}/pc, "
              f"profit {r['profit_unit']}/pc = {r['profit_total']} total ({r['margin_pct']}%)")
        return
    r = quote.ladder(a.exw, a.qty, **_costs(a))
    for t in quote.TERMS:
        print(f"  {t}  {r[t]:>10.2f}")
    print(f"  (insurance {r['insurance_unit']}/pc)")


def cmd_load(a):
    hist = _json(a.history) if a.history else None
    r = load.plan(a.size, a.container, unit_kg=a.kg, history=hist)
    if a.json:
        print(json.dumps(r, indent=2))
        return
    line = f"{r['size']} in {r['container']}: {r['pcs']} pcs"
    if r["calibrated"]:
        line += f" (geometry {r['geometric_pcs']} x {r['factor']} from {r['history_n']} past loads, {r['basis']})"
    else:
        line += f" (geometry only, {r['pattern']}; no history)"
    print(line)
    if "weight_kg" in r:
        print(f"  weight {r['weight_kg']:,} kg of {r['payload_kg']:,} kg payload, limited by {r['limited_by']}")


def cmd_hs(a):
    if a.list:
        for code, desc in hs.list_all():
            print(f"  {code}  {desc}")
        return
    rows = hs.suggest(a.description)
    if a.json:
        print(json.dumps(rows, indent=2, ensure_ascii=False))
        return
    if not rows:
        print("no suggestion: say what kind of tyre or tube it is "
              "(new/retreaded/used, truck/car/tractor...)")
        return
    for r in rows:
        print(f"  {r['code']}  {r['description']}  [{r['confidence']}]")
        print(f"      {r['why']}")
    print("  suggestion only, not a customs ruling; "
          "confirm the 8-10 digit code with your broker")


def cmd_pi(a):
    html = pi.render(_json(a.order))
    if a.out:
        with open(a.out, "w", encoding="utf-8") as f:
            f.write(html)
        print(f"wrote {a.out}")
    else:
        sys.stdout.write(html)


def main(argv=None):
    p = argparse.ArgumentParser(prog="tradekit")
    sub = p.add_subparsers(dest="cmd", required=True)

    m = sub.add_parser("match", help="rank buyers for your company profile")
    m.add_argument("profile")
    m.add_argument("buyers")
    m.add_argument("--mode", default="rules", choices=["rules", "bm25", "hybrid"])
    m.add_argument("--top", type=int, default=10)
    m.add_argument("--json", action="store_true")
    m.set_defaults(fn=cmd_match)

    q = sub.add_parser("inquiry", help="score an inquiry and draft follow-up questions")
    q.add_argument("file", nargs="?")
    q.add_argument("--json", action="store_true")
    q.set_defaults(fn=cmd_inquiry)

    c = sub.add_parser("quote", help="EXW/FOB/CFR/CIF ladder, or profit on a counter-offer")
    c.add_argument("--qty", type=int, required=True)
    c.add_argument("--exw", type=float, help="EXW unit price")
    c.add_argument("--offer", type=float, help="buyer's counter price per unit")
    c.add_argument("--term", default="CIF")
    c.add_argument("--cost", type=float, default=0.0, help="your unit cost (for --offer)")
    c.add_argument("--inland", type=float, default=0.0, help="trucking to port, per shipment")
    c.add_argument("--port-fees", type=float, default=0.0, help="THC, docs, customs, per shipment")
    c.add_argument("--freight", type=float, default=0.0, help="ocean freight, per shipment")
    c.add_argument("--insurance", type=float, default=0.0, help="rate, e.g. 0.003")
    c.set_defaults(fn=cmd_quote)

    l = sub.add_parser("load", help="tyres per container")
    l.add_argument("size")
    l.add_argument("container", choices=sorted(load.CONTAINERS) + [k.lower() for k in load.CONTAINERS])
    l.add_argument("--kg", type=float, help="weight per tyre")
    l.add_argument("--history", help="JSON file of past loads")
    l.add_argument("--json", action="store_true")
    l.set_defaults(fn=cmd_load)

    i = sub.add_parser("pi", help="proforma invoice HTML from an order JSON")
    i.add_argument("order")
    i.add_argument("-o", "--out")
    i.set_defaults(fn=cmd_pi)

    h = sub.add_parser("hs", help="suggest an HS code for a tyre or tube")
    h.add_argument("description", nargs="?")
    h.add_argument("--list", action="store_true", help="print the whole table")
    h.add_argument("--json", action="store_true")
    h.set_defaults(fn=cmd_hs)

    a = p.parse_args(argv)
    if a.cmd == "quote" and a.offer is None and a.exw is None:
        p.error("quote needs --exw or --offer")
    a.fn(a)


if __name__ == "__main__":
    main()
