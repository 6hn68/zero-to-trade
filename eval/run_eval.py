"""Offline evaluation. Run from the repo root: python eval/run_eval.py"""
import json
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from tradekit import buyers, inquiry  # noqa: E402


def ndcg(rels, ideal, k):
    dcg = sum((2 ** r - 1) / math.log2(i + 2) for i, r in enumerate(rels[:k]))
    idcg = sum((2 ** r - 1) / math.log2(i + 2) for i, r in enumerate(sorted(ideal, reverse=True)[:k]))
    return dcg / idcg if idcg else 0.0


def eval_match():
    data = json.load(open("data/buyers.example.json"))
    labels = json.load(open("eval/buyer_labels.json"))
    res = {}
    for mode in ("bm25", "rules", "hybrid"):
        p5s, nd = [], []
        for prof, lab in labels.items():
            if prof.startswith("_"):
                continue
            seller = json.load(open(prof))
            ranked = buyers.rank(seller, data, mode=mode, top=len(data))
            rels = [lab.get(r["name"], 0) for r in ranked]
            p5s.append(sum(1 for r in rels[:5] if r > 0) / 5)
            nd.append(ndcg(rels, list(lab.values()), 10))
        res[mode] = (sum(p5s) / len(p5s), sum(nd) / len(nd))
    return res


def _pairs(d):
    out = set()
    for k, v in d.items():
        for x in (v if isinstance(v, list) else [v]):
            out.add((k, str(x).lower()))
    return out


def eval_extract():
    tp = fp = fn = 0
    misses = []
    for line in open("data/inquiries.example.jsonl"):
        row = json.loads(line)
        got = _pairs(inquiry.extract(row["text"]))
        want = _pairs(row["expected"])
        tp += len(got & want)
        fp += len(got - want)
        fn += len(want - got)
        for m in sorted(want - got):
            misses.append(("missed", m, row["text"][:60]))
        for m in sorted(got - want):
            misses.append(("extra", m, row["text"][:60]))
    p = tp / (tp + fp) if tp + fp else 0
    r = tp / (tp + fn) if tp + fn else 0
    return p, r, tp, fp, fn, misses


if __name__ == "__main__":
    print("buyer matching (2 profiles x 30 buyers, hand labels)")
    print(f"  {'mode':<8} P@5    nDCG@10")
    for mode, (p5, nd) in eval_match().items():
        print(f"  {mode:<8} {p5:.2f}   {nd:.3f}")
    p, r, tp, fp, fn, misses = eval_extract()
    print(f"\ninquiry extraction (20 inquiries, {tp + fn} labelled values)")
    print(f"  precision {p:.2f}  recall {r:.2f}  (tp {tp}, fp {fp}, fn {fn})")
    for kind, (field, val), text in misses:
        print(f"  {kind:<6} {field}={val!r}  <- {text}")
