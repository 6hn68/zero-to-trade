#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
dedupe_leads.py — 客户名单查重合并
Deduplicate a lead list: same company written different ways -> one row.

同一家公司在名单里经常有好几种写法（大小写、标点、Ltd/Co. 后缀、
Tire/Tyre 拼法、国家后缀），不合并的话同一个人会被打两遍。这个脚本
只做一件事：把「看起来是同一家」的行并成一条，保留第一条记录，
被并掉的原始写法列进 aliases，方便人工复核。

只用标准库，Python 3.8 可直接跑。用法见 --help（里面的例子都能直接复制）。

输入：CSV 或 JSON（看扩展名；.json 走 JSON，其余走 CSV）。
  字段：company 必填；country / product / source / email / phone /
  contact / years / note 选填，有就原样带到输出里。表头大小写、
  前后空格随便写，脚本都认；常用中文列名（产品/国家/邮箱/电话/
  联系人/备注/来源）也认（公司列除外，必须写 company，跟 lead_score.py
  一个口径）。CSV 开头的 # 行当免责声明跳过。

输出：--out 写文件（.json 出 JSON，.csv 出 CSV，--format 可强制指定）；
  不给 --out 就把合并后的表打到屏幕上。输出每行多两列：
  aliases（被并掉的原始公司写法，分号隔开）/ merged_count（并进来的条数）。

取舍（写死在代码里，不是可选项）：宁可漏合，不许错合。
  错合一把两个真客户并成一个，丢的是一个客户；漏合只是同一个人
  多打一次电话。所以合并条件收得很紧——见 normalize_company /
  dedupe 的注释，拿不准的一律不并。
"""

import argparse
import csv
import io
import json
import re
import sys
import unicodedata
from typing import Any, Dict, List, Optional, Tuple

# ---------------------------------------------------------------- 归一化常量
# Legal / generic suffixes: stripped from the END of the name, one at a
# time, until the last word is not a suffix any more. Never strip the
# name down to nothing: a company literally called "Trading" keeps it.
# 法律/通用后缀：从名字末尾一个一个往下剥，剥到末尾不是后缀为止。
# 绝不把名字剥空——一家公司要真就叫 "Trading"，这个词就留着。
LEGAL_SUFFIXES = {
    "ltd", "limited", "co", "company", "inc", "corp", "corporation",
    "llc", "llp", "gmbh", "ag", "sa", "sarl", "pte", "pty",
    "fze", "fz", "trading", "general", "group", "international",
    "global", "industries", "industry", "enterprise", "enterprises",
}

# Tire / Tyre are the same word on two sides of the Atlantic; canonicalise
# both (and their plurals) to "tire" so the spelling never splits a company.
# Tire/Tyre 只是英美拼法不同，连同复数一起归到 "tire"，拼法再也不拆散同一家。
TIRE_WORDS = {"tire", "tires", "tyre", "tyres"}

# Country words that may trail a company name ("Gulf Star Tire Nigeria"):
# stripped only from the end, only when at least one core word survives.
# 可能缀在公司名末尾的国家词：只从末尾剥，且至少留一个核心词。
COUNTRY_WORDS = {
    "saudi", "arabia", "uae", "emirates", "nigeria", "egypt", "oman",
    "kenya", "ghana", "tanzania", "turkey", "brazil", "lebanon",
    "qatar", "kuwait", "bahrain", "jordan", "iraq", "india", "china",
    "vietnam", "thailand", "malaysia", "indonesia", "pakistan",
    "bangladesh", "africa", "dubai",
}

# Country aliases: different spellings of the same country must not split
# a merge ("UAE" vs "United Arab Emirates" is one country, not two).
# 国家别名：同个国家的不同写法不能拆散合并。
COUNTRY_ALIASES = {
    "uae": "united arab emirates",
    "u a e": "united arab emirates",
    "united arab emirate": "united arab emirates",
    "usa": "united states",
    "us": "united states",
    "america": "united states",
    "uk": "united kingdom",
    "great britain": "united kingdom",
    "saudi": "saudi arabia",
    "ksa": "saudi arabia",
}

HEADER_ALIASES = {
    "产品": "product", "国家": "country", "邮箱": "email",
    "电话": "phone", "联系人": "contact", "备注": "note",
    "来源": "source", "年份": "years",
}
FALLBACK_ENCODINGS = ("utf-8-sig", "gb18030", "utf-8", "big5", "latin-1")
PLACEHOLDERS = {"", "-", "--", "---", "/", "n/a", "na", "n.a.", "none",
                "null", "nil", "unknown", "tbd", "?", "??", "待定", "待补",
                "暂无", "未知", "无", "未填写"}


# ---------------------------------------------------------------- 小工具
def _clean(value):
    # type: (Any) -> str
    """Cell value -> stripped string. None becomes empty."""
    if value is None:
        return ""
    return str(value).strip()


def _get(row, key, default=""):
    # type: (Dict[str, Any], str, str) -> str
    """Case-insensitive, whitespace-tolerant column lookup."""
    target = key.strip().lower()
    for col, value in row.items():
        if col is not None and str(col).strip().lower() == target:
            return _clean(value)
    return default


def _is_filled(value):
    # type: (str) -> bool
    """「-」「n/a」「待补」这类占位符算没填，跟 lead_score.py 一个口径。"""
    return value.strip().lower() not in PLACEHOLDERS


def _tokens(text):
    # type: (str) -> List[str]
    """NFKC + lower + '&' -> 'and' + drop apostrophes, then split on
    anything that is not a word character. Keeps digits and non-Latin
    letters (so a Chinese name survives); accents are NOT folded."""
    text = unicodedata.normalize("NFKC", text).lower()
    text = text.replace("&", " and ").replace("'", "").replace("’", "")
    return [t for t in re.split(r"[^\w]+", text, flags=re.UNICODE) if t]


# ---------------------------------------------------------------- 归一化
def normalize_country(value):
    # type: (str) -> str
    """Country -> canonical lower-case form ("" when missing/placeholder).
    国家 -> 规范小写（没填/占位符返回空串）。"""
    raw = _clean(value)
    if not _is_filled(raw):
        return ""
    text = " ".join(_tokens(raw))
    return COUNTRY_ALIASES.get(text, text)


def normalize_company(name, country=""):
    # type: (str, str) -> str
    """Company name -> dedupe key core. Steps, in order:

    1. Case / punctuation / whitespace / '&' -> 'and' (see _tokens).
    2. Tire/Tyre (+ plurals) -> "tire".
    3. Strip legal/generic suffixes from the end, repeatedly
       ("... Trading LLC" -> "...", "... Co., Ltd." -> "...").
    4. Strip a trailing country suffix: the row's own country (if any),
       then any known country word ("... Saudi Arabia" -> "...").
    5. Repeat 3-4 until nothing more strips, but never below one token.

    Only the END is stripped: a suffix word in the middle ("Trading
    House Tire") is part of the core and stays. Two names that normalise
    to the same core are treated as the same company ONLY when the
    country rule in dedupe() also agrees.
    """
    tokens = _tokens(name)
    if not tokens:
        return ""
    tokens = ["tire" if t in TIRE_WORDS else t for t in tokens]
    country_tokens = _tokens(country) if _is_filled(country) else []
    changed = True
    while changed and len(tokens) > 1:
        changed = False
        if tokens[-1] in LEGAL_SUFFIXES:
            tokens.pop()
            changed = True
        elif country_tokens and len(tokens) > len(country_tokens) \
                and tokens[-len(country_tokens):] == country_tokens:
            del tokens[-len(country_tokens):]
            changed = True
        elif tokens[-1] in COUNTRY_WORDS:
            tokens.pop()
            changed = True
    return " ".join(tokens)


def dedupe_key(row):
    # type: (Dict[str, Any]) -> Tuple[str, str]
    """(normalised name core, normalised country) for one row."""
    name = _get(row, "company")
    country = _get(row, "country")
    return normalize_company(name, country), normalize_country(country)


# ---------------------------------------------------------------- 读入
class DedupeDataError(Exception):
    """Input file unreadable / missing company column. main() turns this
    into a human-readable message and exits."""


def _decode(raw):
    # type: (bytes) -> str
    for encoding in FALLBACK_ENCODINGS:
        try:
            return raw.decode(encoding)
        except (UnicodeDecodeError, LookupError):
            continue
    return raw.decode("utf-8", errors="replace")


def read_leads(path):
    # type: (str) -> List[Dict[str, Any]]
    """Read a lead list (CSV or JSON by extension). Returns one dict per
    row. Empty file / header-only file -> [] (no crash, by design: an
    empty list is a valid input, not an error). Rows with no company name
    are skipped. A missing company COLUMN is still a loud error, so a
    mislabelled file never silently dedupes on empty names.
    读客户名单（CSV/JSON 看扩展名）。空文件/只有表头 -> []（特意不报错：
    空名单是合法输入）。没有公司名的行跳过；缺 company 列则大声报错，
    免得一张贴错表头的表悄悄按空名字合并。"""
    try:
        with open(path, "rb") as f:
            raw = f.read()
    except FileNotFoundError:
        raise DedupeDataError("找不到文件「%s」。检查一下路径拼写。" % path)
    except OSError as e:
        raise DedupeDataError("打不开文件「%s」：%s"
                              % (path, e.strerror or e))
    if not raw.strip():
        return []
    if path.lower().endswith(".json"):
        return _read_json(raw)
    return _read_csv(raw)


def _read_json(raw):
    # type: (bytes) -> List[Dict[str, Any]]
    try:
        data = json.loads(_decode(raw))
    except ValueError as e:
        raise DedupeDataError("JSON 读不出来：%s" % e)
    if not isinstance(data, list):
        raise DedupeDataError("JSON 顶层必须是一个列表（[...]），每条一个对象。")
    rows = []
    for item in data:
        if not isinstance(item, dict):
            raise DedupeDataError("JSON 里有一条不是对象：%r" % (item,))
        rows.append({_clean(k): v for k, v in item.items()})
    return [r for r in rows if _is_filled(_get(r, "company"))]


def _read_csv(raw):
    # type: (bytes) -> List[Dict[str, Any]]
    text = _decode(raw)
    try:
        csv.field_size_limit(min(sys.maxsize, 10 ** 7))
    except (OverflowError, ValueError):
        pass
    reader = csv.reader(io.StringIO(text, newline=""), strict=True)
    header = None  # type: Optional[List[str]]
    records = []  # type: List[Dict[str, Any]]
    try:
        for row_values in reader:
            if not row_values or all((c or "").strip() == "" for c in row_values):
                continue
            if header is None:
                if (row_values[0] or "").lstrip().startswith("#"):
                    continue
                header = [HEADER_ALIASES.get(h.strip(), h.strip())
                          or "第%d列" % (i + 1)
                          for i, h in enumerate(row_values)]
                continue
            record = {}  # type: Dict[str, Any]
            for col, value in zip(header, row_values):
                if col not in record:
                    record[col] = value
            records.append(record)
    except csv.Error:
        raise DedupeDataError("CSV 里有个引号没闭合（某个字段开头写了 \"，"
                              "后面没写配对的 \"）。备注里有逗号就把整段用"
                              "双引号包起来。")
    if header is None:
        return []
    if "company" not in [h.lower() for h in header]:
        raise DedupeDataError("CSV 缺少 company 列（写 Company / COMPANY / "
                              "' company ' 都行，照 "
                              "examples/dedupe_example.csv 抄表头最省事）。")
    return [r for r in records if _is_filled(_get(r, "company"))]


# ---------------------------------------------------------------- 合并
def dedupe(rows):
    # type: (List[Dict[str, Any]]) -> Tuple[List[Dict[str, Any]], int, int]
    """Merge rows that are the same company. Returns
    (merged rows, groups merged, rows saved).

    Merge rule — deliberately conservative (a wrong merge loses a real
    customer; a missed merge only costs one extra call):
      * normalised name cores differ -> NEVER merge, whatever else matches.
      * cores equal AND countries equal (after alias normalisation) -> merge.
      * cores equal AND one side has no country -> merge; the kept row
        takes the country from the merged row when its own is blank.
      * cores equal AND both countries present and different -> DO NOT
        merge. Same name in two countries may be two companies, or one
        company with two branches — the script cannot tell, so it leaves
        both rows alone for a human to judge.

    The first row is kept as-is (original spelling, original fields);
    later rows fold into it: their distinct original company spellings
    go into "aliases", "merged_count" counts them.
    """
    kept = []  # type: List[Dict[str, Any]]
    index = {}  # type: Dict[Tuple[str, str], int]
    for row in rows:
        core, country = dedupe_key(row)
        if not core:
            continue
        # A row with no country merges under the empty-country key only
        # when no country-specific row with the same core exists yet;
        # otherwise it joins that country's group (same company, the
        # country was just missing from one spelling).
        target = None  # type: Optional[int]
        if (core, country) in index:
            target = index[(core, country)]
        elif not country:
            for key, pos in index.items():
                if key[0] == core:
                    target = pos
                    break
        else:
            # Country present: only join a group whose country is empty
            # (a spelling that never said which country). A group with a
            # DIFFERENT country is a different company — leave it alone.
            if (core, "") in index:
                target = index[(core, "")]
        if target is None:
            item = dict(row)
            item["aliases"] = []
            item["merged_count"] = 0
            kept.append(item)
            index[(core, country)] = len(kept) - 1
            continue
        item = kept[target]
        spelling = _get(row, "company")
        kept_spelling = _get(item, "company")
        if spelling and spelling != kept_spelling \
                and spelling not in item["aliases"]:
            item["aliases"].append(spelling)
        if not _is_filled(_get(item, "country")) \
                and _is_filled(_get(row, "country")):
            item["country"] = _get(row, "country")
            # The group now carries a country: re-key it so later rows
            # with that country find it directly.
            old_key = (core, "")
            if index.get(old_key) == target:
                del index[old_key]
                index[(core, normalize_country(_get(row, "country")))] = target
        item["merged_count"] += 1
    # Groups = kept rows that absorbed at least one other row; rows saved
    # = all absorbed rows. (A group of 3 spellings is 1 group, 2 rows saved.)
    groups_merged = sum(1 for item in kept if item["merged_count"] > 0)
    rows_saved = sum(item["merged_count"] for item in kept)
    return kept, groups_merged, rows_saved


# ---------------------------------------------------------------- 输出
def render_table(results, groups_merged, rows_saved, total_in):
    # type: (List[Dict[str, Any]], int, int, int) -> str
    lines = ["输入 %d 条 -> 输出 %d 条，合并 %d 组，省了 %d 条。"
             % (total_in, len(results), groups_merged, rows_saved)]
    if not results:
        lines.append("名单是空的：没有可合并、也没有可输出的行。")
        return "\n".join(lines) + "\n"
    lines.append("")
    for i, item in enumerate(results, 1):
        aliases = "; ".join(item["aliases"])
        extra = "（并进 %d 条：%s）" % (item["merged_count"], aliases) \
            if item["merged_count"] else ""
        country = _get(item, "country")
        lines.append("%d. %s%s%s" % (i, _get(item, "company"),
                                     (" [" + country + "]") if country else "",
                                     (" " + extra) if extra else ""))
    return "\n".join(lines) + "\n"


def render_csv(results):
    # type: (List[Dict[str, Any]]) -> str
    # Keep the input column order (first row's key order), aliases and
    # merged_count appended at the end — reordering columns would shift
    # values under the wrong headers in Excel.
    if results:
        fieldnames = [k for k in results[0].keys()
                      if k not in ("aliases", "merged_count")]
    else:
        fieldnames = ["company", "country", "product", "source", "email",
                      "phone", "years", "contact", "note"]
    fieldnames = fieldnames + ["aliases", "merged_count"]
    buf = io.StringIO(newline="")
    writer = csv.DictWriter(buf, fieldnames=fieldnames, lineterminator="\n",
                            extrasaction="ignore")
    writer.writeheader()
    for item in results:
        out = dict(item)
        out["aliases"] = "; ".join(item.get("aliases", []))
        writer.writerow(out)
    return buf.getvalue()


def render_json(results, source_file, groups_merged, rows_saved, total_in):
    # type: (List[Dict[str, Any]], str, int, int, int) -> str
    payload = {
        "source_file": source_file,
        "total_in": total_in,
        "total_out": len(results),
        "groups_merged": groups_merged,
        "rows_saved": rows_saved,
        "leads": results,
    }
    return json.dumps(payload, ensure_ascii=False, indent=2) + "\n"


def build_parser():
    # type: () -> argparse.ArgumentParser
    p = argparse.ArgumentParser(
        prog="dedupe_leads.py",
        description="客户名单查重合并：同一家公司的不同写法并成一条（只用标准库，不联网）",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""可直接复制的例子:
  python3 scripts/dedupe_leads.py examples/dedupe_example.csv
  python3 scripts/dedupe_leads.py my_leads.csv --out clean_leads.csv
  python3 scripts/dedupe_leads.py my_leads.json --out clean_leads.json
  python3 scripts/dedupe_leads.py my_leads.csv --out clean.json --format json

输入 CSV/JSON 至少要有一列叫 company，其余列（country/product/source/
email/phone/contact/years/note）有就原样带出、没有也能跑。照
examples/dedupe_example.csv 抄表头最省事。

合并取舍（宁可漏合，不许错合）：名字核心词不同绝不合并；同名但国家
不同（两边国家都填了）也不合并，留给人工判断；只有国家缺失的一方
才会被并进有国家的一方。被并掉的原始写法都列在 aliases 里。""")
    p.add_argument("input_path", help="客户名单 CSV 或 JSON 的路径")
    p.add_argument("--out", help="把合并后的名单写到这个文件（.csv/.json，"
                                 "不给就只打到屏幕上）")
    p.add_argument("--format", choices=["csv", "json"],
                   help="输出格式：不给就按 --out 的扩展名猜（.json 出 JSON，"
                        "其余出 CSV）")
    return p


def main():
    # type: () -> None
    parser = build_parser()
    if len(sys.argv) == 1:
        parser.print_usage(sys.stderr)
        print("\n没给参数：不知道怎么填就跑 python3 scripts/dedupe_leads.py "
              "--help，里面有能直接复制的例子。", file=sys.stderr)
        raise SystemExit(2)
    args = parser.parse_args()
    try:
        rows = read_leads(args.input_path)
    except DedupeDataError as e:
        raise SystemExit("错误：%s" % e)
    results, groups_merged, rows_saved = dedupe(rows)
    summary = "输入 %d 条 -> 输出 %d 条，合并 %d 组，省了 %d 条。" \
        % (len(rows), len(results), groups_merged, rows_saved)
    print(summary)
    if args.out:
        fmt = args.format
        if fmt is None:
            fmt = "json" if args.out.lower().endswith(".json") else "csv"
        if fmt == "json":
            text = render_json(results, args.input_path, groups_merged,
                               rows_saved, len(rows))
        else:
            text = render_csv(results)
        try:
            with open(args.out, "w", encoding="utf-8", newline="") as f:
                f.write(text)
        except OSError as e:
            raise SystemExit("错误：写不进「%s」：%s（换个目录，或先关掉打开"
                             "它的 Excel）" % (args.out, e.strerror or e))
        print("已写入 %s" % args.out)
    else:
        sys.stdout.write(render_table(results, groups_merged, rows_saved,
                                      len(rows)))


if __name__ == "__main__":
    main()
