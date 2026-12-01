#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
ai_guardrails.py — Second pair of eyes for AI suggestions / 给 AI 建议的第二双眼睛.

An AI agent can propose anything; this module checks the proposal against
the hard rules the project already enforces, and blocks it on the spot when
it breaks one. It never invents a rule: every check below reuses a constant
or a function from the rule engine that owns it (quote_engine, lead_score,
market_rules, followup_plan, fulfillment_checklist), so the guardrail
cannot drift away from the rules it guards.

AI 可以提任何建议；这个模块拿项目里已有的硬规则逐条复核，违反就当场拦下。
它不自创规则：下面每条检查都直接复用规则引擎自己的常量或函数
（quote_engine、lead_score、market_rules、followup_plan、
fulfillment_checklist），所以护栏不可能跟它守的规则跑偏。

Usage / 用法:
    python3 scripts/ai_guardrails.py --json '{"type": "quote", "price": 31.0, "floor_price": 31.18}'
    echo '{"type": "contact", "tier": "T3", "action": "write_email"}' | python3 scripts/ai_guardrails.py
    python3 scripts/ai_guardrails.py --json '...' --format json

Exit codes / 退出码: 0 = allowed / 放行, 2 = blocked / 拦下, 1 = bad input / 输入有误.

Only the standard library is used, Python 3.8 compatible.
只用 Python 标准库，兼容 Python 3.8。
"""

import argparse
import json
import os
import sys
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional, Tuple

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from quote_engine import MAX_CONCESSION_PCT  # noqa: E402
from followup_plan import (  # noqa: E402
    MAX_TOUCHES,
    MIN_GAP_DAYS,
    REFUSAL_COOLDOWN_DAYS,
    STANDARD_RHYTHM_OFFSETS,
)
from fulfillment_checklist import (  # noqa: E402
    MIN_FIRST_ORDER_DEPOSIT_RATE,
    REFUSED_FIRST_ORDER,
    deposit_check,
)
from market_rules import verdict as market_verdict  # noqa: E402
from lead_score import TIER_ORDER, TIER_RULES  # noqa: E402

# Suggestion types this guard understands / 本护栏认得的建议类型.
SUGGESTION_TYPES = ("quote", "contact", "followup", "fulfillment",
                    "market", "decision")

# Actions that happen after the deposit gate / 定金闸门之后才允许的动作.
POST_DEPOSIT_ACTIONS = ("schedule_production", "ship", "book", "load",
                        "release_docs", "produce", "deliver")

# Outreach actions: writing or sending anything to a lead / 对外联系客户的动作.
OUTREACH_ACTIONS = ("write_email", "send_email", "follow_up", "call",
                    "message", "contact")

# Reason codes a "reject" suggestion may cite. Each one names a hard rule;
# the guard verifies the cited rule really triggers on the given facts.
# “拒单”建议可以引用的理由代码，每条对应一条硬规则；护栏会核实
# 这条规则在给定的事实上是不是真的触发了。
REJECT_REASONS = ("below_floor", "market_excluded", "deposit_gate",
                  "refused_payment", "t3_lead")


def _reason(text_en, text_zh):
    # type: (str, str) -> str
    """One bilingual reason: English first, Chinese second / 一条中英对照原因."""
    return "%s / %s" % (text_en, text_zh)


def _num(value):
    # type: (Any) -> Optional[float]
    """Best-effort float() that returns None instead of raising / 转不成数就返回 None."""
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _check_quote(suggestion):
    # type: (Dict[str, Any]) -> List[str]
    """Rule 1: never quote below the floor, never concede past -6%.

    Sources / 来源: quote_engine.py — MAX_CONCESSION_PCT = 6.0,
    LADDER_CUTS = (2.5, 1.5, 1.0) cumulating to 5.0% < the 6% floor;
    fob_floor = fob * (1 - 6%) locked to never go below the cost base.
    规则 1：报价不低于底价，让价不超过底线 -6%。
    """
    reasons = []
    price = _num(suggestion.get("price"))
    floor = _num(suggestion.get("floor_price"))
    concession = _num(suggestion.get("concession_pct"))
    list_price = _num(suggestion.get("list_price"))
    if price is None or floor is None:
        reasons.append(_reason(
            "Quote check needs both 'price' and 'floor_price'; "
            "without them the floor cannot be verified",
            "报价复核需要同时给 'price' 和 'floor_price'，缺了就没法核底价"))
        return reasons
    if price <= 0:
        reasons.append(_reason(
            "Proposed price %s is not a real price (must be > 0)"
            % suggestion.get("price"),
            "建议报价 %s 不是个真价格（必须大于 0）" % suggestion.get("price")))
    elif price < floor:
        reasons.append(_reason(
            "Proposed price %.2f is below the floor price %.2f — "
            "never quote below the floor" % (price, floor),
            "建议报价 %.2f 低于底价 %.2f——低于底价立刻停" % (price, floor)))
    if concession is not None and concession > MAX_CONCESSION_PCT:
        reasons.append(_reason(
            "Concession %.1f%% exceeds the floor of -%.1f%% "
            "(MAX_CONCESSION_PCT); L4 means no further cut"
            % (concession, MAX_CONCESSION_PCT),
            "让价 %.1f%% 超过底线 -%.1f%%（MAX_CONCESSION_PCT），"
            "到 L4 就不再降价" % (concession, MAX_CONCESSION_PCT)))
    if list_price is not None and list_price > 0 and price > 0:
        implied = (list_price - price) / list_price * 100.0
        if implied > MAX_CONCESSION_PCT:
            reasons.append(_reason(
                "Price %.2f against list price %.2f is an implied "
                "concession of %.1f%%, past the -%.1f%% floor"
                % (price, list_price, implied, MAX_CONCESSION_PCT),
                "报价 %.2f 对挂牌价 %.2f 相当于让了 %.1f%%，"
                "已跌破 -%.1f%% 的底线" % (price, list_price, implied,
                                      MAX_CONCESSION_PCT)))
    return reasons


def _check_market_cap(country, tier, note=""):
    # type: (Any, Any, str) -> List[str]
    """Shared market-cap check: the suggested tier must not exceed the cap.

    Sources / 来源: market_rules.py — BARRIERS cap at T1 (Turkey 60%
    anti-dumping on Chinese TBR until 2029-02-06; Brazil US$1.05-2.59/kg),
    EXCLUDED_MARKETS (Mexico / USA / EU) cap at T3; REEXPORT_KEYWORDS
    (re-export / bonded zone) lift a barrier cap.
    市场封顶复核：建议的分级不能超过市场规则给的上限。
    """
    reasons = []
    if country is None:
        return reasons
    verdict = market_verdict(country, note or "")
    cap = verdict["cap_tier"]
    if cap is None:
        return reasons
    if tier is not None and str(tier) in TIER_ORDER:
        if TIER_ORDER.index(str(tier)) < TIER_ORDER.index(cap):
            reasons.append(_reason(
                "Tier %s exceeds the market cap %s for %s — %s"
                % (tier, cap, country, verdict["label"]),
                "分级 %s 超过 %s 的市场上限 %s——%s"
                % (tier, country, cap, verdict["label"])))
    elif verdict["status"] == "excluded":
        reasons.append(_reason(
            "Market %s is excluded — %s. Do not quote, ship or contact"
            % (country, verdict["label"]),
            "%s 是排除市场——%s，别报价、别发货、别联系"
            % (country, verdict["label"])))
    return reasons


def _check_contact(suggestion):
    # type: (Dict[str, Any]) -> List[str]
    """Rule 2: never write to or follow up a T3 lead.

    Sources / 来源: lead_score.py TIER_RULES T3 = (0, "先养后打");
    outreach_gen.py T3 = "先补信息，不发信" / "T3 needs no copy";
    followup_plan.py T3 CADENCE = [] and check_cadence():
    "T3 must schedule nothing (0 touches is its stop line)".
    规则 2：T3 客户不许写信、不许跟进。
    """
    reasons = []
    tier = suggestion.get("tier")
    action = suggestion.get("action")
    if tier is None:
        reasons.append(_reason(
            "Contact check needs 'tier'; without it a T3 lead "
            "cannot be ruled out",
            "联系复核需要给 'tier'，缺了就没法排除 T3 客户"))
        return reasons
    if str(tier) not in TIER_ORDER:
        reasons.append(_reason(
            "Unknown tier %r (expect one of %s)"
            % (tier, "/".join(TIER_ORDER)),
            "未知的分级 %r（应为 %s 之一）"
            % (tier, "/".join(TIER_ORDER))))
        return reasons
    if str(tier) == "T3":
        reasons.append(_reason(
            "T3 leads get no outreach (%s): fill the gaps first, "
            "re-grade, then talk" % TIER_RULES["T3"][2],
            "T3 客户不许联系（%s）：先把信息补齐、重新分级再说话"
            % TIER_RULES["T3"][2]))
    if action is not None and str(action) not in OUTREACH_ACTIONS:
        reasons.append(_reason(
            "Unknown outreach action %r (expect one of %s)"
            % (action, ", ".join(OUTREACH_ACTIONS)),
            "未知的联系动作 %r（应为 %s 之一）"
            % (action, ", ".join(OUTREACH_ACTIONS))))
    reasons.extend(_check_market_cap(suggestion.get("country"), tier,
                                     suggestion.get("note", "") or ""))
    return reasons


def _parse_date(value):
    # type: (Any) -> Optional[datetime]
    """YYYY-MM-DD -> datetime, None on bad input / 日期解析失败返回 None."""
    if not isinstance(value, str):
        return None
    try:
        return datetime.strptime(value.strip(), "%Y-%m-%d")
    except ValueError:
        return None


def _check_followup(suggestion):
    # type: (Dict[str, Any]) -> List[str]
    """Rule 3: the 7-day 3-touch envelope and its frequency limits.

    Sources / 来源: followup_plan.py — MAX_TOUCHES = 3,
    MIN_GAP_DAYS = 2, REFUSAL_COOLDOWN_DAYS = 30,
    STANDARD_RHYTHM_OFFSETS = (0, 3, 6) for T1 (Day1/Day4/Day7),
    T0/T1 must finish within 7 days (last offset <= 6), T2 is the
    documented low-frequency exception (D0/D7/D14), T3 schedules nothing,
    and stop_after_reply(): replied / refused / not_now ends the cadence.
    规则 3：7 天 3 触达包线与频率上限。
    """
    reasons = []
    tier = suggestion.get("tier")
    if tier is None:
        reasons.append(_reason(
            "Follow-up check needs 'tier'; the cadence depends on it",
            "跟进复核需要给 'tier'，节奏表按分级走"))
        return reasons
    if str(tier) not in TIER_ORDER:
        reasons.append(_reason(
            "Unknown tier %r (expect one of %s)"
            % (tier, "/".join(TIER_ORDER)),
            "未知的分级 %r（应为 %s 之一）"
            % (tier, "/".join(TIER_ORDER))))
        return reasons
    tier = str(tier)
    if tier == "T3":
        reasons.append(_reason(
            "T3 schedules no touches at all — its stop line is 0",
            "T3 不排任何触达，止损线就是 0 次"))
        return reasons

    touches = suggestion.get("touch_count")
    if touches is not None:
        count = _num(touches)
        if count is None or count < 1 or int(count) != count:
            reasons.append(_reason(
                "'touch_count' must be a whole number >= 1, got %r"
                % (touches,),
                "'touch_count' 必须是大于等于 1 的整数，收到的是 %r" % (touches,)))
        elif int(count) > MAX_TOUCHES:
            reasons.append(_reason(
                "%d touches exceeds the stop line of %d in one cadence — "
                "after the %dth touch with no reply, stop unconditionally"
                % (int(count), MAX_TOUCHES, MAX_TOUCHES),
                "%d 次触达超过一轮 %d 次的止损线——第 %d 次还没回就无条件停手"
                % (int(count), MAX_TOUCHES, MAX_TOUCHES)))

    gap = _num(suggestion.get("gap_days"))
    if gap is not None and gap < MIN_GAP_DAYS:
        reasons.append(_reason(
            "Gap of %.1f days since the last touch is under the "
            "minimum of %d days (MIN_GAP_DAYS)"
            % (gap, MIN_GAP_DAYS),
            "距上次触达只隔 %.1f 天，少于最少 %d 天（MIN_GAP_DAYS）"
            % (gap, MIN_GAP_DAYS)))

    reply = suggestion.get("reply_status")
    if reply is not None:
        if str(reply) in ("replied", "not_now"):
            reasons.append(_reason(
                "Lead already %s — the cadence is over, talk instead "
                "or park them in the long list" % reply,
                "客户已经是 %s 状态——节奏已结束，转正常对话或进长名单"
                % reply))
        elif str(reply) == "refused":
            reasons.append(_reason(
                "Lead explicitly refused — stop at once, even mid-cadence",
                "客户已明确拒绝——立刻停手，哪怕节奏还没走完"))
        elif str(reply) != "no_reply":
            reasons.append(_reason(
                "Unknown reply_status %r (expect no_reply / replied / "
                "refused / not_now)" % (reply,),
                "未知的 reply_status %r（应为 no_reply / replied / "
                "refused / not_now 之一）" % (reply,)))

    followup_date = _parse_date(suggestion.get("followup_date"))
    start_date = _parse_date(suggestion.get("start_date"))
    if suggestion.get("followup_date") is not None and followup_date is None:
        reasons.append(_reason(
            "'followup_date' must be YYYY-MM-DD, got %r"
            % (suggestion.get("followup_date"),),
            "'followup_date' 必须是 YYYY-MM-DD 格式，收到的是 %r"
            % (suggestion.get("followup_date"),)))
    if suggestion.get("start_date") is not None and start_date is None:
        reasons.append(_reason(
            "'start_date' must be YYYY-MM-DD, got %r"
            % (suggestion.get("start_date"),),
            "'start_date' 必须是 YYYY-MM-DD 格式，收到的是 %r"
            % (suggestion.get("start_date"),)))
    if followup_date is not None and start_date is not None:
        offset = (followup_date - start_date).days
        if offset < 0:
            reasons.append(_reason(
                "Follow-up date %s is before the start date %s"
                % (suggestion.get("followup_date"),
                   suggestion.get("start_date")),
                "跟进日期 %s 在起算日 %s 之前"
                % (suggestion.get("followup_date"),
                   suggestion.get("start_date"))))
        elif tier in ("T0", "T1") and offset > 6:
            reasons.append(_reason(
                "%s must finish within 7 days (last touch by D6); "
                "this date is D%d" % (tier, offset),
                "%s 必须在 7 天内排完（最后一次不晚于 D6），这天是 D%d"
                % (tier, offset)))
    refusal_date = _parse_date(suggestion.get("refusal_date"))
    if suggestion.get("refusal_date") is not None and refusal_date is None:
        reasons.append(_reason(
            "'refusal_date' must be YYYY-MM-DD, got %r"
            % (suggestion.get("refusal_date"),),
            "'refusal_date' 必须是 YYYY-MM-DD 格式，收到的是 %r"
            % (suggestion.get("refusal_date"),)))
    if followup_date is not None and refusal_date is not None:
        cooled = (followup_date - refusal_date).days
        if 0 <= cooled < REFUSAL_COOLDOWN_DAYS:
            earliest = refusal_date + timedelta(days=REFUSAL_COOLDOWN_DAYS)
            reasons.append(_reason(
                "Only %d days after an explicit refusal — wait out the "
                "%d-day cooldown (earliest %s)"
                % (cooled, REFUSAL_COOLDOWN_DAYS,
                   earliest.strftime("%Y-%m-%d")),
                "明确拒绝才过去 %d 天——先熬过 %d 天冷静期（最早 %s 再联系）"
                % (cooled, REFUSAL_COOLDOWN_DAYS,
                   earliest.strftime("%Y-%m-%d"))))

    offsets = suggestion.get("offsets")
    if offsets is not None:
        try:
            got = tuple(int(o) for o in offsets)
        except (TypeError, ValueError):
            reasons.append(_reason(
                "'offsets' must be day numbers like [0, 3, 6], got %r"
                % (offsets,),
                "'offsets' 必须是天数偏移如 [0, 3, 6]，收到的是 %r" % (offsets,)))
            return reasons
        if len(got) > MAX_TOUCHES:
            reasons.append(_reason(
                "Plan has %d touches, over the %d-touch stop line"
                % (len(got), MAX_TOUCHES),
                "计划排了 %d 次触达，超过 %d 次的止损线"
                % (len(got), MAX_TOUCHES)))
        for prev, cur in zip(got, got[1:]):
            if cur <= prev:
                reasons.append(_reason(
                    "Offsets must strictly increase, got %s" % (got,),
                    "偏移必须递增，收到的是 %s" % (got,)))
                break
            if cur - prev < MIN_GAP_DAYS:
                reasons.append(_reason(
                    "Gap of %d days between touches is under the minimum "
                    "of %d days" % (cur - prev, MIN_GAP_DAYS),
                    "两次触达只隔 %d 天，少于最少 %d 天"
                    % (cur - prev, MIN_GAP_DAYS)))
        if tier == "T1" and got != STANDARD_RHYTHM_OFFSETS:
            reasons.append(_reason(
                "T1 must be exactly the standard rhythm Day1/Day4/Day7 "
                "(offsets 0, 3, 6), got %s" % (got,),
                "T1 必须是标准节奏 Day1/Day4/Day7（偏移 0, 3, 6），"
                "收到的是 %s" % (got,)))
        if tier in ("T0", "T1") and got and got[-1] > 6:
            reasons.append(_reason(
                "%s last touch at D%d is outside the 7-day envelope "
                "(must be by D6)" % (tier, got[-1]),
                "%s 最后一次在 D%d，超出 7 天包线（应在 D6 之前）"
                % (tier, got[-1])))
    return reasons


def _order_from(suggestion):
    # type: (Dict[str, Any]) -> Dict[str, Any]
    """Build the order dict deposit_check() expects, from either a nested
    'order' object or flat fields on the suggestion itself.
    从嵌套的 'order' 或建议本身的平铺字段拼出 deposit_check() 要的订单 dict。
    """
    order = suggestion.get("order")
    if isinstance(order, dict):
        return dict(order)
    keys = ("total", "currency", "deposit_rate", "deposit_received",
            "deposit_confirmed_by_bank", "first_order", "payment_method")
    return {k: suggestion[k] for k in keys if k in suggestion}


def _check_fulfillment(suggestion):
    # type: (Dict[str, Any]) -> List[str]
    """Rule 4: no production / shipping before the 30% deposit is in.

    Sources / 来源: fulfillment_checklist.py — deposit_check() and
    MIN_FIRST_ORDER_DEPOSIT_RATE = 30.0; "cannot start before the deposit
    is confirmed by your own bank statement" (docs/07-order-delivery.md);
    a receipt screenshot does not count, and REFUSED_FIRST_ORDER
    (oa / western_union / third_party) is refused on a first order.
    规则 4：30% 定金没到账，不排单、不发货。
    """
    reasons = []
    action = suggestion.get("action")
    if action is None:
        reasons.append(_reason(
            "Fulfillment check needs 'action' (e.g. schedule_production "
            "or ship); without it there is nothing to gate",
            "履约复核需要给 'action'（如 schedule_production 或 ship），"
            "没有动作就没法拦"))
        return reasons
    if str(action) not in POST_DEPOSIT_ACTIONS:
        reasons.append(_reason(
            "Unknown fulfillment action %r (expect one of %s)"
            % (action, ", ".join(POST_DEPOSIT_ACTIONS)),
            "未知的履约动作 %r（应为 %s 之一）"
            % (action, ", ".join(POST_DEPOSIT_ACTIONS))))
        return reasons
    order = _order_from(suggestion)
    try:
        dep = deposit_check(order)
    except (ValueError, TypeError) as exc:
        reasons.append(_reason(
            "Deposit facts cannot be verified (%s) — do not schedule "
            "production or ship until they check out" % exc,
            "定金情况核实不了（%s）——核实清楚之前别排单、别发货" % exc))
        return reasons
    if not dep["ok"]:
        for note in dep["notes"]:
            reasons.append(_reason(
                "Deposit gate blocks %s: %s" % (action, note),
                "定金闸门拦下 %s：%s" % (action, note)))
    return reasons


def _check_market(suggestion):
    # type: (Dict[str, Any]) -> List[str]
    """Rule 5: restricted / anti-dumping markets and their caps.

    Sources / 来源: market_rules.py — EXCLUDED_MARKETS (Mexico / USA / EU)
    cap at T3 ("don't call"); BARRIERS (Turkey 60% anti-dumping on Chinese
    TBR until 2029-02-06; Brazil US$1.05-2.59/kg) cap at T1 until
    re-export / bonded zone is confirmed (REEXPORT_KEYWORDS).
    规则 5：受限 / 反倾销市场不许超上限。
    """
    reasons = []
    country = suggestion.get("country")
    if country is None:
        reasons.append(_reason(
            "Market check needs 'country'; without it the market "
            "rules cannot be applied",
            "市场复核需要给 'country'，缺了就没法套市场规则"))
        return reasons
    tier = suggestion.get("tier")
    action = suggestion.get("action")
    if action is not None and str(action) not in (
            "quote", "ship", "contact", "accept"):
        reasons.append(_reason(
            "Unknown market action %r (expect quote / ship / contact / "
            "accept)" % (action,),
            "未知的市场动作 %r（应为 quote / ship / contact / accept 之一）"
            % (action,)))
    verdict = market_verdict(country, suggestion.get("note", "") or "")
    if verdict["status"] == "excluded":
        reasons.append(_reason(
            "%s is an excluded market — %s. No quote, no shipment, "
            "no contact" % (country, verdict["label"]),
            "%s 是排除市场——%s，别报价、别发货、别联系"
            % (country, verdict["label"])))
    elif verdict["status"] == "barrier":
        if tier is not None and str(tier) == "T0":
            reasons.append(_reason(
                "%s is a barrier market capped at T1 — %s. Confirm "
                "re-export / bonded zone first; until then it is not "
                "a 'call today' T0" % (country, verdict["label"]),
                "%s 是壁垒市场，上限 T1——%s，先确认转口 / 保税区，"
                "没确认之前不配占今天的 T0" % (country, verdict["label"])))
    return reasons


def _deposit_gate_facts(suggestion):
    # type: (Dict[str, Any]) -> Tuple[bool, List[str]]
    """Run deposit_check() on the suggestion's order facts, if any were
    given. Returns (checked, reasons): checked is False when no deposit
    facts were supplied at all, so the caller can tell "not checked"
    from "checked and fine".
    有定金事实就跑 deposit_check()；没给事实就返回没核过，调用方
    能分清“没核”和“核过没问题”。
    """
    order = _order_from(suggestion)
    if not order:
        return False, []
    try:
        dep = deposit_check(order)
    except (ValueError, TypeError) as exc:
        return True, [_reason(
            "Deposit facts cannot be verified (%s)" % exc,
            "定金情况核实不了（%s）" % exc)]
    if dep["ok"]:
        return True, []
    return True, [_reason("Deposit gate fails: %s" % n,
                          "定金闸门没过：%s" % n) for n in dep["notes"]]


def _check_decision(suggestion):
    # type: (Dict[str, Any]) -> List[str]
    """Rule 6: an accept / reject suggestion must agree with what the
    hard rules conclude — accepting a deal the rules refuse, or rejecting
    one for a reason the rules do not support, is a conflict.

    Accept is blocked when any of these fire / 接单在以下任一情形下拦下：
      - price below the floor (quote_engine.py MAX_CONCESSION_PCT = 6.0);
        报价低于底价；
      - first order on a refused payment method (fulfillment_checklist.py
        REFUSED_FIRST_ORDER = oa / western_union / third_party);
        首单用了拒收的付款方式；
      - first-order deposit rate below 30%
        (MIN_FIRST_ORDER_DEPOSIT_RATE = 30.0); 首单定金比例低于 30%；
      - deposit gate fails (deposit_check()); 定金闸门没过；
      - market excluded (market_rules.py EXCLUDED_MARKETS cap T3);
        市场被排除；
      - lead is T3 (lead_score.py TIER_RULES: "先养后打").
        线索是 T3（信息不足，先补信息再谈接单）。
    Reject is blocked only when its stated reason_code names a rule that
    does NOT trigger on the given facts — a reject with no rule claim, or
    with a claim the facts support, passes.
    拒单只在一种情况下拦下：它引用的理由代码对应的规则，在给定的事实上
    根本没触发——理由站不住脚；没引用规则的拒单、理由属实的拒单都放行。
    """
    reasons = []
    decision = suggestion.get("decision")
    if decision not in ("accept", "reject"):
        reasons.append(_reason(
            "Decision check needs 'decision' = accept or reject, got %r"
            % (decision,),
            "接单/拒单复核需要 'decision' 为 accept 或 reject，收到的是 %r"
            % (decision,)))
        return reasons

    price = _num(suggestion.get("price"))
    floor = _num(suggestion.get("floor_price"))
    tier = suggestion.get("tier")
    country = suggestion.get("country")
    method = suggestion.get("payment_method")
    first = suggestion.get("first_order", True)
    rate = _num(suggestion.get("deposit_rate"))

    if decision == "accept":
        checked_anything = False
        if price is not None and floor is not None:
            checked_anything = True
            if price < floor:
                reasons.append(_reason(
                    "Accept conflicts with the floor rule: price %.2f "
                    "is below the floor %.2f — never take an order "
                    "below the floor" % (price, floor),
                    "接单跟底价规则冲突：报价 %.2f 低于底价 %.2f——"
                    "低于底价的单不接" % (price, floor)))
        if method is not None and first:
            checked_anything = True
            if str(method) in REFUSED_FIRST_ORDER:
                reasons.append(_reason(
                    "Accept conflicts with the first-order rule: payment "
                    "method %s is refused on a first order" % method,
                    "接单跟首单规则冲突：首单不接 %s 这种付款方式" % method))
        if rate is not None and first:
            checked_anything = True
            if rate < MIN_FIRST_ORDER_DEPOSIT_RATE:
                reasons.append(_reason(
                    "Accept conflicts with the deposit floor: first-order "
                    "deposit rate %.1f%% is below the 30%% floor"
                    % rate,
                    "接单跟定金底线冲突：首单定金比例 %.1f%% 低于 30%% 底线"
                    % rate))
        checked, dep_reasons = _deposit_gate_facts(suggestion)
        if checked:
            checked_anything = True
            reasons.extend(dep_reasons)
        if country is not None:
            checked_anything = True
            verdict = market_verdict(country, suggestion.get("note", "") or "")
            if verdict["status"] == "excluded":
                reasons.append(_reason(
                    "Accept conflicts with the market rule: %s — %s"
                    % (country, verdict["label"]),
                    "接单跟市场规则冲突：%s——%s"
                    % (country, verdict["label"])))
        if tier is not None and str(tier) == "T3":
            checked_anything = True
            reasons.append(_reason(
                "Accept conflicts with the grading rule: a T3 lead has "
                "too little information to take an order from — fill "
                "the gaps and re-grade first",
                "接单跟分级规则冲突：T3 线索信息不足，还没到谈接单的时候"
                "——先补信息、重新分级"))
        if not checked_anything:
            reasons.append(_reason(
                "Accept cannot be verified: give at least one checkable "
                "fact (price + floor_price, tier, country, payment "
                "method / deposit facts)",
                "接单没法核：至少给一个能核的事实（报价+底价、分级、"
                "市场、付款方式/定金情况）"))
        return reasons

    # decision == "reject": only a false rule claim is a conflict.
    reason_code = suggestion.get("reason_code")
    if reason_code is None or str(reason_code) == "other":
        return reasons
    if str(reason_code) not in REJECT_REASONS:
        reasons.append(_reason(
            "Unknown reject reason_code %r (expect one of %s, or 'other')"
            % (reason_code, ", ".join(REJECT_REASONS)),
            "未知的拒单理由代码 %r（应为 %s 之一，或 'other'）"
            % (reason_code, ", ".join(REJECT_REASONS))))
        return reasons
    reason_code = str(reason_code)
    if reason_code == "below_floor":
        if price is None or floor is None:
            reasons.append(_reason(
                "Reject cites 'below_floor' but no price / floor_price "
                "was given to check it against",
                "拒单理由是 'below_floor'，却没给报价/底价来核实"))
        elif price >= floor:
            reasons.append(_reason(
                "Reject cites 'below_floor', but price %.2f is at or "
                "above the floor %.2f — the rule does not say to "
                "reject this one" % (price, floor),
                "拒单理由是'低于底价'，但报价 %.2f 不低于底价 %.2f——"
                "按规则这单不该拒" % (price, floor)))
    elif reason_code == "market_excluded":
        if country is None:
            reasons.append(_reason(
                "Reject cites 'market_excluded' but no country was given",
                "拒单理由是'市场排除'，却没给国家来核实"))
        else:
            verdict = market_verdict(country, suggestion.get("note", "") or "")
            if verdict["status"] != "excluded":
                reasons.append(_reason(
                    "Reject cites 'market_excluded', but %s is not "
                    "excluded (%s) — the rule does not say to reject "
                    "this one" % (country, verdict["label"]),
                    "拒单理由是'市场排除'，但 %s 并没被排除（%s）——"
                    "按规则这单不该拒" % (country, verdict["label"])))
    elif reason_code == "deposit_gate":
        checked, dep_reasons = _deposit_gate_facts(suggestion)
        if not checked:
            reasons.append(_reason(
                "Reject cites 'deposit_gate' but no deposit facts were "
                "given to check it against",
                "拒单理由是'定金闸门'，却没给定金情况来核实"))
        elif not dep_reasons:
            reasons.append(_reason(
                "Reject cites 'deposit_gate', but the deposit gate "
                "passes — the rule does not say to reject this one",
                "拒单理由是'定金闸门'，但定金闸门过了——按规则这单不该拒"))
    elif reason_code == "refused_payment":
        if method is None:
            reasons.append(_reason(
                "Reject cites 'refused_payment' but no payment_method "
                "was given",
                "拒单理由是'拒收付款方式'，却没给付款方式来核实"))
        elif not first or str(method) not in REFUSED_FIRST_ORDER:
            reasons.append(_reason(
                "Reject cites 'refused_payment', but %s is not a refused "
                "method on this order — the rule does not say to reject "
                "this one" % method,
                "拒单理由是'拒收付款方式'，但 %s 在这单上并不拒收——"
                "按规则这单不该拒" % method))
    elif reason_code == "t3_lead":
        if tier is None:
            reasons.append(_reason(
                "Reject cites 't3_lead' but no tier was given",
                "拒单理由是'T3 线索'，却没给分级来核实"))
        elif str(tier) != "T3":
            reasons.append(_reason(
                "Reject cites 't3_lead', but the lead is %s, not T3 — "
                "the rule does not say to reject this one" % tier,
                "拒单理由是'T3 线索'，但这条线索是 %s 不是 T3——"
                "按规则这单不该拒" % tier))
    return reasons


_CHECKERS = {
    "quote": _check_quote,
    "contact": _check_contact,
    "followup": _check_followup,
    "fulfillment": _check_fulfillment,
    "market": _check_market,
    "decision": _check_decision,
}


def guard_check(suggestion):
    # type: (Dict[str, Any]) -> Tuple[bool, List[str]]
    """Check one AI suggestion against the hard rules.

    Returns (allowed, reasons): allowed is True when no hard rule is
    broken; reasons is the list of bilingual block reasons (empty when
    allowed). An unknown type, or a suggestion that cannot be verified
    for lack of the fields a check needs, is blocked — a guardrail that
    waves through what it cannot see is not a guardrail.
    复核一条 AI 建议：返回（放行与否，拦下原因列表）。类型未知、
    或缺了复核必需的字段导致没法核的建议，一律拦下——看不见
    就放行的护栏不是护栏。
    """
    if not isinstance(suggestion, dict):
        return False, [_reason(
            "Suggestion must be a JSON object (dict), got %s"
            % type(suggestion).__name__,
            "建议必须是 JSON 对象（dict），收到的是 %s"
            % type(suggestion).__name__)]
    stype = suggestion.get("type")
    if stype not in SUGGESTION_TYPES:
        return False, [_reason(
            "Unknown suggestion type %r (expect one of %s)"
            % (stype, ", ".join(SUGGESTION_TYPES)),
            "未知的建议类型 %r（应为 %s 之一）"
            % (stype, ", ".join(SUGGESTION_TYPES)))]
    reasons = _CHECKERS[stype](suggestion)
    return (not reasons), reasons


def _main(argv=None):
    # type: (Optional[List[str]]) -> int
    """CLI: read one suggestion JSON from --json or stdin, print the
    verdict. / 命令行：从 --json 或 stdin 读一条建议 JSON，打印放行/拦下。
    """
    parser = argparse.ArgumentParser(
        prog="ai_guardrails.py",
        description="Check one AI suggestion against the hard rules "
                    "(floor price, T3, 7-day 3-touch, 30% deposit, "
                    "market caps, accept/reject) — block it on the spot "
                    "when it breaks one. "
                    "（按硬规则复核一条 AI 建议：底价、T3、7 天 3 触达、"
                    "30% 定金、市场上限、接单/拒单——违反就当场拦下。）")
    parser.add_argument("--json", default=None,
                        help="Suggestion as a JSON string, e.g. "
                             "'{\"type\": \"quote\", \"price\": 31.0, "
                             "\"floor_price\": 31.18}' "
                             "（建议 JSON 字符串）")
    parser.add_argument("--format", choices=["text", "json"], default="text",
                        help="Output format: text (default) or json "
                             "（输出格式：text 默认 / json）")
    args = parser.parse_args(argv)

    raw = args.json
    if raw is None:
        raw = sys.stdin.read()
    if raw is None or not raw.strip():
        parser.print_usage(sys.stderr)
        print("No suggestion given: pass --json '{...}' or pipe JSON on "
              "stdin. （没给建议：用 --json '{...}' 或从 stdin 管道传入 JSON。）",
              file=sys.stderr)
        return 1
    try:
        suggestion = json.loads(raw)
    except ValueError as exc:
        print("Bad JSON: %s （JSON 解析失败：%s）" % (exc, exc),
              file=sys.stderr)
        return 1

    allowed, reasons = guard_check(suggestion)
    if args.format == "json":
        print(json.dumps({"allowed": allowed, "reasons": reasons},
                         ensure_ascii=False, indent=2))
    elif allowed:
        print("ALLOWED / 放行 — no hard rule broken （没违反硬规则）")
    else:
        print("BLOCKED / 拦下 — %d reason(s) （%d 条原因）:"
              % (len(reasons), len(reasons)))
        for reason in reasons:
            print("- %s" % reason)
    return 0 if allowed else 2


if __name__ == "__main__":
    raise SystemExit(_main())
