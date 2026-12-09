"""Optional: let an LLM fill fields the regex missed, then check its work.

The model never gets the last word. A value it returns is kept only if
it can be found in the inquiry text (sizes after normalising, ports and
payment terms by keyword). Anything else is counted as "blocked".

Usage, with an OpenAI-compatible endpoint (DeepSeek shown):

    DEEPSEEK_API_KEY=... python eval/llm_extract.py --model deepseek-chat

No key, no network: the regex results in eval/run_eval.py do not need it.
"""
import argparse
import json
import os
import re
import sys
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from tradekit import inquiry  # noqa: E402
from tradekit.sizes import SizeError, normalize  # noqa: E402
from run_eval import _pairs  # noqa: E402

PROMPT = """Extract order facts from this tyre buyer message. Reply with JSON only,
keys (omit unknown): sizes (list), quantity (list like "2x40HQ", "1x20GP",
"1x container", "500 pcs"), port, incoterm (EXW/FOB/CFR/CIF/DAP/DDP),
payment (one of T/T, T/T deposit, L/C, D/P, CAD, Western Union), lead_time
(the exact phrase). Do not guess.

Message: {text}"""


def openai_call(model, base="https://api.deepseek.com"):
    key = os.environ["DEEPSEEK_API_KEY"]

    def call(prompt):
        req = urllib.request.Request(
            base + "/chat/completions",
            data=json.dumps({"model": model, "temperature": 0, "max_tokens": 300,
                             "messages": [{"role": "user", "content": prompt}]}).encode(),
            headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.load(r)["choices"][0]["message"]["content"]
    return call


def parse(reply):
    m = re.search(r"\{.*\}", reply, re.S)
    if not m:
        return {}
    try:
        d = json.loads(m.group(0))
    except json.JSONDecodeError:
        return {}
    return {k: v for k, v in d.items() if k in inquiry.WEIGHTS and v}


def grounded(field, value, text):
    low = text.lower()
    if field == "sizes":
        try:
            return normalize(value) in [normalize(s) for s in inquiry.find_sizes(text)] or \
                value.replace(" ", "").lower() in low.replace(" ", "")
        except SizeError:
            return False
    if field == "port":
        return value.lower() in low
    if field == "lead_time":
        return value.lower() in low
    if field == "incoterm":
        v = value.upper()
        alias = {"CFR": ["CFR", "CNF", "C&F"]}.get(v, [v])
        return any(re.search(r"(?<![A-Za-z])" + re.escape(a) + r"(?![A-Za-z])", text, re.I) for a in alias)
    if field == "payment":
        keys = {"T/T": ["tt", "t/t", "transfer"], "T/T deposit": ["%"], "L/C": ["lc", "l/c", "letter of credit"],
                "D/P": ["d/p"], "CAD": ["cad", "against documents"], "Western Union": ["western union"]}
        flat = low.replace(" ", "")
        return any(k.replace(" ", "") in flat for k in keys.get(value, []))
    if field == "quantity":
        n = re.match(r"(\d+)", str(value))
        return bool(n) and n.group(1) in text
    return False


def guard(fields, text):
    kept, blocked = {}, 0
    for k, v in fields.items():
        vals = v if isinstance(v, list) else [v]
        ok = [x for x in vals if isinstance(x, str) and grounded(k, x, text)]
        blocked += len(vals) - len(ok)
        if ok:
            kept[k] = ok if k in ("sizes", "quantity") else ok[0]
    return kept, blocked


def score(rows_got, rows_want):
    tp = fp = fn = 0
    for got, want in zip(rows_got, rows_want):
        g, w = _pairs(got), _pairs(want)
        tp += len(g & w); fp += len(g - w); fn += len(w - g)
    return (tp / (tp + fp) if tp + fp else 0, tp / (tp + fn) if tp + fn else 0)


def run(call):
    rows = [json.loads(l) for l in open("data/inquiries.example.jsonl")]
    raw, guarded, merged, blocked = [], [], [], 0
    for r in rows:
        fields = parse(call(PROMPT.format(text=r["text"])))
        if fields.get("sizes"):
            try:
                fields["sizes"] = [normalize(s) for s in fields["sizes"]]
            except SizeError:
                pass
        raw.append(fields)
        g, b = guard(fields, r["text"])
        blocked += b
        guarded.append(g)
        base = inquiry.extract(r["text"])
        merged.append({**g, **base})  # regex wins on conflict
    want = [r["expected"] for r in rows]
    return {"llm_raw": score(raw, want), "llm_guarded": score(guarded, want),
            "regex_plus_llm": score(merged, want), "blocked": blocked, "calls": len(rows)}


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="deepseek-chat")
    a = ap.parse_args()
    print(json.dumps(run(openai_call(a.model)), indent=2))
