"""Proforma invoice as a single printable HTML file.

Input is a JSON order (see data/order.example.json). Totals are computed
here, not trusted from the input, and every string is HTML-escaped.
"""
import datetime as dt
from html import escape

REQUIRED = ("pi_no", "seller", "buyer", "incoterm", "port", "currency", "items")


def totals(order):
    lines = []
    for it in order["items"]:
        qty = int(it["qty"])
        price = float(it["unit_price"])
        if qty <= 0 or price < 0:
            raise ValueError(f"bad line: {it}")
        lines.append((it, qty, price, round(qty * price, 2)))
    subtotal = round(sum(l[3] for l in lines), 2)
    deposit_pct = float(order.get("deposit_pct", 0))
    deposit = round(subtotal * deposit_pct / 100, 2)
    return lines, subtotal, deposit


def _party(p):
    rows = [escape(p.get("name", ""))]
    for k in ("address", "country", "email", "phone"):
        if p.get(k):
            rows.append(escape(str(p[k])))
    return "<br>".join(rows)


def render(order, today=None):
    for k in REQUIRED:
        if k not in order:
            raise ValueError(f"order is missing {k!r}")
    today = today or dt.date.today()
    valid = today + dt.timedelta(days=int(order.get("valid_days", 15)))
    lines, subtotal, deposit = totals(order)
    cur = escape(order["currency"])
    body = []
    for i, (it, qty, price, amount) in enumerate(lines, 1):
        body.append(
            "<tr><td>{}</td><td>{}</td><td>{}</td><td class=n>{:,}</td>"
            "<td class=n>{:,.2f}</td><td class=n>{:,.2f}</td></tr>".format(
                i, escape(it["description"]), escape(it.get("pattern", "")),
                qty, price, amount))
    pay = escape(order.get("payment", ""))
    bank = order.get("bank") or {}
    bank_html = "<br>".join(f"{escape(k)}: {escape(str(v))}" for k, v in bank.items()) \
        or "<em>bank details to be filled in</em>"
    return f"""<!doctype html>
<html><head><meta charset="utf-8"><title>PI {escape(order['pi_no'])}</title>
<style>
body{{font:13px/1.45 Arial,sans-serif;margin:32px;color:#111}}
h1{{font-size:20px;margin:0 0 4px}} table{{border-collapse:collapse;width:100%;margin:16px 0}}
td,th{{border:1px solid #999;padding:5px 7px;text-align:left}} .n{{text-align:right}}
.cols{{display:flex;gap:32px}} .cols div{{flex:1}} small{{color:#555}}
@media print{{body{{margin:12mm}}}}
</style></head><body>
<h1>PROFORMA INVOICE</h1>
<small>No. {escape(order['pi_no'])} &middot; Date {today.isoformat()} &middot; Valid until {valid.isoformat()}</small>
<div class=cols><div><b>Seller</b><br>{_party(order['seller'])}</div>
<div><b>Buyer</b><br>{_party(order['buyer'])}</div></div>
<table><tr><th>#</th><th>Description</th><th>Pattern</th><th class=n>Qty</th>
<th class=n>Unit price ({cur})</th><th class=n>Amount ({cur})</th></tr>
{''.join(body)}
<tr><td colspan=5 class=n><b>Total {escape(order['incoterm'])} {escape(order['port'])}</b></td>
<td class=n><b>{subtotal:,.2f}</b></td></tr></table>
<p><b>Payment:</b> {pay}{f" &mdash; deposit {deposit:,.2f} {cur}" if deposit else ""}</p>
<p><b>Shipment:</b> {escape(order.get('shipment', 'to be confirmed'))}</p>
<p><b>Bank:</b><br>{bank_html}</p>
<p><small>Prices are {escape(order['incoterm'])} (Incoterms 2020). Goods remain the seller's property until paid in full.</small></p>
</body></html>
"""
