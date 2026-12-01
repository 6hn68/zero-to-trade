#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
learn_weights.py — Learn lead-score weights from past deals.
从历史成交数据里学客户打分权重。

Reads a history file (CSV or JSON) where each row is one past lead plus
whether it closed (deal = 1/0), and suggests new weights for the scoring
tables in lead_score.py. Suggestion only: it never touches lead_score.py
or its defaults — you decide whether to adopt a suggestion, and by hand.
只用标准库，Python 3.8+ 可直接跑。

Algorithm in one sentence / 算法一句话：
  For each scoring leaf (e.g. source=referral), compare how often it shows
  up among closed deals vs among lost deals; suggested weight = current
  weight x (1 + won_rate - lost_rate), clamped to 0–2x the current weight.
  每个打分项分别算它在成交组里的出现率减去在未成交组里的出现率，
  建议权重 = 现有权重 x (1 + 差值)，夹在现有权重的 0–2 倍之间。

Usage / 用法：
  python3 scripts/learn_weights.py examples/learn_weights_example.csv
  python3 scripts/learn_weights.py history.csv --format json
  python3 scripts/learn_weights.py history.csv --out suggested_weights.json
  python3 scripts/learn_weights.py history.json

Input / 输入：
  CSV: same columns as examples/leads_example.csv (company/country/product/
  source/email/phone/years/contact/note), PLUS one outcome column named
  deal (or 成交 / outcome). deal = 1/yes/won/成交 means closed,
  0/no/lost/未成交 means lost. Header case/spacing is forgiving, like
  lead_score.py; lines starting with # before the header are skipped.
  CSV：跟 examples/leads_example.csv 同样的列，再加一列成交结果 deal
  （也认 成交 / outcome）。deal 填 1/yes/won/成交 = 成了，
  0/no/lost/未成交 = 没成。表头大小写/空格随便写，表头前的 # 行当注释跳过。
  JSON: a list of objects with the same field names.
  JSON：一列对象组成的数组，字段名同上。

Output / 输出：
  Plain-language explanations, one line per scoring leaf (which weight goes
  up/down and why), followed by the suggested-weights JSON. --format json
  prints only the JSON; --out writes the JSON to a file.
  一句句大白话说明（每项权重往上还是往下、为什么），后面跟建议权重 JSON。
  --format json 只打印 JSON；--out 把 JSON 写进文件。

Exit codes / 退出码：0 = suggestions printed; 2 = bad data (empty file,
only closed or only lost deals, a whole input column empty, unknown deal
value) — the message says what is missing, no traceback.
0 = 建议已出；2 = 数据有问题（空文件、只有成交或只有未成交、某列全空、
成交值写错了）——报错会说清缺什么，不抛 traceback。
"""

import argparse
import csv
import io
import json
import os
import sys
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

# Feature definitions come from lead_score.py so the learned weights always
# mean the same thing as the weights being scored. Same-folder import, the
# way lead_score.py imports market_rules.py.
# 特征定义直接取 lead_score.py 的那套常量，学出来的权重跟正在用的打分口径
# 永远是同一套东西。跟 lead_score.py import market_rules.py 一个做法。
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import lead_score as ls  # noqa: E402


class LearnWeightsError(Exception):
    """Bad history data. main() turns this into a plain-language error + exit 2."""


# Outcome values / 成交结果认哪些写法
WON_VALUES = {"1", "yes", "y", "true", "won", "deal", "closed", "成交", "成单", "已成交"}
LOST_VALUES = {"0", "no", "n", "false", "lost", "no deal", "未成交", "没成交", "丢单"}
OUTCOME_COLUMNS = ("deal", "成交", "outcome")
# Columns the learning needs; if one of these is empty in EVERY row, that
# dimension cannot be learned and the run stops with a clear message.
# 学习要用的列；某一列在所有行里都是空的，那个维度就学不出来，直接报错停下。
REQUIRED_COLUMNS = ("email", "phone", "source", "years")
SIGNAL_COLUMNS = ("note", "product", "contact")
MIN_ROWS_WARNING = 10  # fewer rows than this: still runs, but warns the result is thin


# ------------------------------------------------------------------ leaves
# One leaf = one tunable number in lead_score.py. Caps (CONTACT_W cap 40,
# SIGNAL_W cap 20) are not learned — they are ceilings, not weights.
# 一叶 = lead_score.py 里一个能调的数。封顶值（联系方式封顶 40、采购信号
# 封顶 20）不是权重，不参与学习，原样保留。
def _leaves():
    # type: () -> List[Tuple[str, str, str, int]]
    leaves = []  # type: List[Tuple[str, str, str, int]]
    for key in ("email_phone", "email_only", "phone_only", "wa_bonus"):
        leaves.append(("CONTACT_W", key, _contact_label(key), ls.CONTACT_W[key]))
    for key in ("referral", "trade_show", "customs", "linkedin", "search"):
        leaves.append(("SOURCE_W", key, _source_label(key), ls.SOURCE_W[key]))
    for label in ls.SIGNAL_W:
        if label == "cap":
            continue
        leaves.append(("SIGNAL_W", label, label, ls.SIGNAL_W[label]))
    for label in ls.MATURITY_W:
        leaves.append(("MATURITY_W", label, label, ls.MATURITY_W[label]))
    return leaves


def _contact_label(key):
    # type: (str) -> str
    return {"email_phone": "邮箱+电话", "email_only": "只有邮箱",
            "phone_only": "只有电话", "wa_bonus": "WhatsApp 加成"}.get(key, key)


def _source_label(key):
    # type: (str) -> str
    return {"referral": "转介绍", "trade_show": "展会", "customs": "海关数据",
            "linkedin": "领英", "search": "搜索"}.get(key, key)


# ------------------------------------------------------------------ reading
def _decode(raw):
    # type: (bytes) -> str
    for encoding in ls.FALLBACK_ENCODINGS:
        try:
            return raw.decode(encoding)
        except (UnicodeDecodeError, LookupError):
            continue
    return raw.decode("utf-8", errors="replace")


def _read_csv(path):
    # type: (str) -> List[Dict[str, Any]]
    try:
        with open(path, "rb") as f:
            raw = f.read()
    except FileNotFoundError:
        raise LearnWeightsError("找不到文件「%s」。检查一下路径拼写。" % path)
    except OSError as e:
        raise LearnWeightsError("打不开文件「%s」：%s" % (path, e.strerror or e))
    if not raw.strip():
        raise LearnWeightsError("文件是空的：%s" % path)
    try:
        csv.field_size_limit(min(sys.maxsize, 10 ** 7))
    except (OverflowError, ValueError):
        pass
    reader = csv.reader(io.StringIO(_decode(raw), newline=""), strict=True)
    header = None  # type: Optional[List[str]]
    records = []  # type: List[Dict[str, Any]]
    try:
        for row_values in reader:
            if not row_values or all((c or "").strip() == "" for c in row_values):
                continue
            if header is None:
                if (row_values[0] or "").lstrip().startswith("#"):
                    continue
                header = [ls.HEADER_ALIASES.get(h.strip(), h.strip())
                          or "第%d列" % (i + 1)
                          for i, h in enumerate(row_values)]
                continue
            record = {}  # type: Dict[str, Any]
            for col, value in zip(header, row_values):
                if col not in record:
                    record[col] = value
            records.append(record)
    except csv.Error:
        raise LearnWeightsError("CSV 里有个引号没闭合（某个字段开头写了 \"，后面没写配对的 \"）。"
                                "检查一下出问题的那行：引号要成对出现；备注里有逗号就把整段用双引号包起来。")
    if header is None:
        raise LearnWeightsError("这个 CSV 没有表头行（第一行得是列名，比如 company,deal）。")
    rows = [r for r in records if any(ls._clean(v) for v in r.values())]
    if not rows:
        raise LearnWeightsError("表头读到了，但下面一行数据都没有。")
    return rows


def _read_json(path):
    # type: (str) -> List[Dict[str, Any]]
    try:
        with open(path, "rb") as f:
            raw = f.read()
    except FileNotFoundError:
        raise LearnWeightsError("找不到文件「%s」。检查一下路径拼写。" % path)
    except OSError as e:
        raise LearnWeightsError("打不开文件「%s」：%s" % (path, e.strerror or e))
    if not raw.strip():
        raise LearnWeightsError("文件是空的：%s" % path)
    try:
        data = json.loads(_decode(raw))
    except ValueError as e:
        raise LearnWeightsError("JSON 解析失败：%s（检查一下括号和引号是否成对）" % e)
    if not isinstance(data, list):
        raise LearnWeightsError("JSON 顶层得是一个数组（[ {...}, {...} ]），现在是 %s。"
                                % type(data).__name__)
    rows = [r for r in data if isinstance(r, dict)
            and any(ls._clean(v) for v in r.values())]
    if not rows:
        raise LearnWeightsError("JSON 里一行数据都没有。")
    return rows


def read_history(path):
    # type: (str) -> List[Dict[str, Any]]
    if path.lower().endswith(".json"):
        return _read_json(path)
    return _read_csv(path)


# ------------------------------------------------------------------ features
def _outcome(row):
    # type: (Dict[str, Any]) -> Optional[bool]
    """deal column -> True (closed) / False (lost) / None (missing)."""
    for col in OUTCOME_COLUMNS:
        value = ls._get(row, col)
        if ls._is_filled(value):
            norm = value.strip().lower()
            if norm in WON_VALUES:
                return True
            if norm in LOST_VALUES:
                return False
            raise LearnWeightsError("成交结果列写错了：「%s」既不是成交也不是未成交。"
                                    "成交填 1/yes/成交，未成交填 0/no/未成交。" % value)
    return None


def features_of(row):
    # type: (Dict[str, Any]) -> Dict[str, bool]
    """Which scoring leaves this row has, using lead_score's own definitions.

    The keys are (group, key) pairs matching _leaves(); a missing contact
    channel simply sets none of the three contact leaves.
    这一行命中了哪些打分项，定义跟 lead_score.py 完全一致。
    """
    feats = {}  # type: Dict[str, bool]
    email, phone = ls._has_email(row), ls._has_phone(row)
    if email and phone:
        feats[("CONTACT_W", "email_phone")] = True
    elif email:
        feats[("CONTACT_W", "email_only")] = True
    elif phone:
        feats[("CONTACT_W", "phone_only")] = True
    if ls.WHATSAPP_RE.search(ls._get(row, "phone")):
        feats[("CONTACT_W", "wa_bonus")] = True
    source = ls.score_source(row)[1].split("(")[0]
    if source not in ls.SOURCE_W:
        source = "search"
    feats[("SOURCE_W", source)] = True
    for hit in ls.score_buying(row)[1]:
        feats[("SIGNAL_W", hit)] = True
    feats[("MATURITY_W", ls.score_maturity(row)[1])] = True
    return feats


# ------------------------------------------------------------------ learning
def _round_half_up(x):
    # type: (float) -> int
    """round() is banker's rounding (round(2.5) == 2); weights want .5 up."""
    return int(x + 0.5)


def learn(rows):
    # type: (List[Dict[str, Any]]) -> Dict[str, Any]
    """Rows -> suggested weights + one plain-language line per leaf.

    Raises LearnWeightsError (clean exit 2, no traceback) when the data
    cannot support a comparison: no rows, no outcome column, only one
    outcome class, or a whole input column empty.
    """
    if not rows:
        raise LearnWeightsError("一行数据都没有，学不出权重。")
    outcomes = []
    for i, row in enumerate(rows, 1):
        try:
            won = _outcome(row)
        except LearnWeightsError as e:
            raise LearnWeightsError("第 %d 行：%s" % (i, e))
        if won is None:
            raise LearnWeightsError("缺成交结果列：每行都要有一列 deal（也认 成交 / outcome），"
                                    "填 1/yes/成交 = 成了，0/no/未成交 = 没成。")
        outcomes.append(won)
    n_won = sum(1 for w in outcomes if w)
    n_lost = len(outcomes) - n_won
    if n_won == 0:
        raise LearnWeightsError("只有未成交、没有成交，没法对比：至少要有一行成交和一行未成交。")
    if n_lost == 0:
        raise LearnWeightsError("只有成交、没有未成交，没法对比：至少要有一行成交和一行未成交。")

    for col in REQUIRED_COLUMNS:
        if not any(ls._is_filled(ls._get(r, col)) for r in rows):
            raise LearnWeightsError("「%s」列全空：所有行都没填，学不出这个维度的权重，"
                                    "先补数据再跑。" % col)
    if not any(ls._is_filled(ls._get(r, col))
               for r in rows for col in SIGNAL_COLUMNS):
        raise LearnWeightsError("note/product/contact 三列全空：没有采购信号的文字，"
                                "学不出信号权重，先补数据再跑。")

    feat_rows = [features_of(r) for r in rows]
    warnings = []  # type: List[str]
    if len(rows) < MIN_ROWS_WARNING:
        warnings.append("样本只有 %d 行（建议 20 行以上），这个建议仅供参考，"
                        "别直接照着改默认值。" % len(rows))

    leaves_out = []  # type: List[Dict[str, Any]]
    suggested = {}  # type: Dict[str, Dict[str, int]]
    current = {}  # type: Dict[str, Dict[str, int]]
    for group, key, label, cur in _leaves():
        won_hits = sum(1 for i, f in enumerate(feat_rows)
                       if outcomes[i] and f.get((group, key)))
        lost_hits = sum(1 for i, f in enumerate(feat_rows)
                        if not outcomes[i] and f.get((group, key)))
        won_rate = won_hits / float(n_won)
        lost_rate = lost_hits / float(n_lost)
        diff = won_rate - lost_rate
        if won_hits == 0 and lost_hits == 0:
            new = cur
            note = "这项在数据里一次都没出现过，学不出来，沿用现有权重。"
        elif cur == 0:
            new = 0
            note = "现有权重就是 0 分，出现率再高也加不上去，先在 lead_score.py 里定个底数再学。"
        else:
            new = max(0, min(2 * cur, _round_half_up(cur * (1.0 + diff))))
            note = ""
        if new > cur:
            direction = "上调"
        elif new < cur:
            direction = "下调"
        else:
            direction = "不变"
        leaves_out.append({
            "group": group, "key": key, "label": label,
            "current": cur, "suggested": new,
            "won": won_hits, "lost": lost_hits,
            "won_rate": round(won_rate, 3), "lost_rate": round(lost_rate, 3),
            "diff": round(diff, 3), "direction": direction, "note": note,
        })
        suggested.setdefault(group, {})[key] = new
        current.setdefault(group, {})[key] = cur

    explanations = []
    for leaf in leaves_out:
        line = ("{label}：成交的 {n_won} 家里 {won} 家有这项（{won_pct:.0f}%），"
                "没成交的 {n_lost} 家里 {lost} 家有（{lost_pct:.0f}%），"
                "建议 {cur} 分 → {new} 分（{direction}）。"
                .format(label=leaf["label"], n_won=n_won, won=leaf["won"],
                        won_pct=leaf["won_rate"] * 100, n_lost=n_lost,
                        lost=leaf["lost"], lost_pct=leaf["lost_rate"] * 100,
                        cur=leaf["current"], new=leaf["suggested"],
                        direction=leaf["direction"]))
        if leaf["note"]:
            line += " " + leaf["note"]
        explanations.append(line)

    return {
        "generated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
        "method": ("每个打分项分别算它在成交组里的出现率减去在未成交组里的出现率，"
                   "建议权重 = 现有权重 x (1 + 差值)，夹在现有权重的 0–2 倍之间。"),
        "total": len(rows), "won": n_won, "lost": n_lost,
        "win_rate": round(n_won / float(len(rows)), 3),
        "current_weights": current,
        "suggested_weights": suggested,
        "caps_unchanged": {"CONTACT_W": {"cap": ls.CONTACT_W["cap"]},
                           "SIGNAL_W": {"cap": ls.SIGNAL_W["cap"]}},
        "leaves": leaves_out,
        "explanations": explanations,
        "warnings": warnings,
    }


# ------------------------------------------------------------------ output
def render_text(result):
    # type: (Dict[str, Any]) -> str
    lines = ["共 %d 条历史线索 · 成交 %d 条 · 未成交 %d 条 · 成交率 %.0f%%"
             % (result["total"], result["won"], result["lost"],
                result["win_rate"] * 100),
             "算法：%s" % result["method"],
             ""]
    lines += result["explanations"]
    if result["warnings"]:
        lines += [""] + ["注意：%s" % w for w in result["warnings"]]
    lines += ["",
              "只给建议，不改 lead_score.py 的默认值：想采纳哪项，自己手动改 "
              "CONTACT_W / SOURCE_W / SIGNAL_W / MATURITY_W 里的数。",
              "封顶值没动（联系方式封顶 %d 分、采购信号封顶 %d 分）。"
              % (result["caps_unchanged"]["CONTACT_W"]["cap"],
                 result["caps_unchanged"]["SIGNAL_W"]["cap"]),
              "",
              "--- 建议权重 JSON ---"]
    return "\n".join(lines)


def render_json(result):
    # type: (Dict[str, Any]) -> str
    return json.dumps(result, ensure_ascii=False, indent=2)


def build_parser():
    # type: () -> argparse.ArgumentParser
    p = ls._ZhArgumentParser(
        prog="learn_weights.py",
        description="从历史成交数据里学客户打分权重（只给建议，不改默认值）",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""可直接复制的例子:
  python3 scripts/learn_weights.py examples/learn_weights_example.csv
  python3 scripts/learn_weights.py history.csv --format json
  python3 scripts/learn_weights.py history.csv --out suggested_weights.json
  python3 scripts/learn_weights.py history.json

输入：CSV（跟 examples/leads_example.csv 同样的列 + 一列 deal）或 JSON 数组。
deal 填 1/yes/won/成交 = 成了，0/no/lost/未成交 = 没成；缺 deal 列、
只有成交或只有未成交、某列全空，都会报错退出（退出码 2）。

算法一句话：每个打分项算它在成交组里的出现率减去在未成交组里的出现率，
建议权重 = 现有权重 x (1 + 差值)，夹在现有权重的 0–2 倍之间。

输出：每项权重的大白话说明（往上/往下调、为什么）+ 建议权重 JSON。
JSON 里 current_weights 是 lead_score.py 现在的数，suggested_weights 是
学出来的建议数，leaves 里有每一项的成交组/未成交组出现率和差值。""")
    p.add_argument("history_path", help="历史成交数据 CSV 或 JSON 的路径")
    p.add_argument("--format", choices=["text", "json"], default="text",
                   help="输出格式：text=大白话说明 + JSON(默认) / json=只打印 JSON")
    p.add_argument("--out", help="把建议权重 JSON 写到文件")
    return p


def main():
    # type: () -> None
    parser = build_parser()
    if len(sys.argv) == 1:
        parser.print_usage(sys.stderr)
        print("\n没给参数：不知道怎么填就跑 python3 scripts/learn_weights.py --help，"
              "里面有能直接复制的例子。", file=sys.stderr)
        raise SystemExit(2)
    args = parser.parse_args()
    try:
        rows = read_history(args.history_path)
        result = learn(rows)
    except LearnWeightsError as e:
        print("错误：%s" % e, file=sys.stderr)
        raise SystemExit(2)
    result["source_file"] = args.history_path
    text = render_json(result) if args.format == "json" else (
        render_text(result) + "\n" + render_json(result))
    if not text.endswith("\n"):
        text += "\n"
    sys.stdout.write(text)
    if args.out:
        try:
            with open(args.out, "w", encoding="utf-8", newline="") as f:
                f.write(render_json(result) + "\n")
        except OSError as e:
            print("错误：写不进「%s」：%s（换个目录，或先关掉打开它的 Excel）"
                  % (args.out, e.strerror or e), file=sys.stderr)
            raise SystemExit(2)
        print("已写入 %s" % args.out)


if __name__ == "__main__":
    main()
