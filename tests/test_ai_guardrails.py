#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Tests for scripts/ai_guardrails.py — the second pair of eyes.

Run: python3 -m unittest discover -s tests -v   (from the repo root)
Only the standard library is used, same rule as the scripts themselves.

Every hard rule gets at least one "breaks it -> blocked with a reason"
test and one "plays by it -> allowed" test, plus boundary tests at
exactly the floor price and exactly the 30% deposit.
每条硬规则至少一个“违反→拦下且原因非空”测试和一个“合规→放行”测试，
再加底价与 30% 定金两个边界值测试。

All data is fictional. No real company names, prices, contacts or places.
数据全部虚构，不含真实公司名、价格、联系方式或地点。
"""

import json
import subprocess
import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "scripts"))

import ai_guardrails as ag  # noqa: E402


def check(suggestion):
    # type: (dict) -> tuple
    """Shorthand for guard_check / guard_check 的简写."""
    return ag.guard_check(suggestion)


def run_cli(*args, stdin=None):
    # type: (tuple, str) -> tuple
    """Run the guardrail CLI; return (exit_code, stdout+stderr)."""
    proc = subprocess.run(
        [sys.executable, str(REPO_ROOT / "scripts" / "ai_guardrails.py"),
         *args],
        input=stdin, capture_output=True, text=True, cwd=REPO_ROOT)
    return proc.returncode, proc.stdout + proc.stderr


# A compliant order: total 10000 (fictional), 30% deposit received and
# confirmed on our own bank statement. / 一笔合规订单：总价 10000（虚构），
# 30% 定金已收且经自家银行流水确认。
GOOD_ORDER = {
    "total": 10000.0, "currency": "USD", "deposit_rate": 30,
    "deposit_received": 3000.0, "deposit_confirmed_by_bank": True,
    "first_order": True, "payment_method": "tt_deposit",
}


class TestGuardrailReusesRealRules(unittest.TestCase):
    def test_constants_come_from_the_rule_engines(self):
        # The guardrail must not keep its own copy of the numbers: if a
        # rule engine moves, the guard moves with it.
        # 护栏不许自己抄一份数字：规则引擎一动，护栏必须跟着动。
        self.assertEqual(ag.MAX_CONCESSION_PCT, 6.0)
        self.assertEqual(ag.MAX_TOUCHES, 3)
        self.assertEqual(ag.MIN_GAP_DAYS, 2)
        self.assertEqual(ag.REFUSAL_COOLDOWN_DAYS, 30)
        self.assertEqual(ag.MIN_FIRST_ORDER_DEPOSIT_RATE, 30.0)
        self.assertEqual(ag.STANDARD_RHYTHM_OFFSETS, (0, 3, 6))

    def test_unknown_type_is_blocked(self):
        allowed, reasons = check({"type": "teleport"})
        self.assertFalse(allowed)
        self.assertTrue(reasons)

    def test_non_dict_is_blocked(self):
        allowed, reasons = check(["quote"])
        self.assertFalse(allowed)
        self.assertTrue(reasons)

    def test_reasons_are_bilingual(self):
        # English first, Chinese second, separated by " / ".
        # 英文在前、中文在后，中间用 " / " 分隔。
        _, reasons = check({"type": "quote", "price": 1.0,
                            "floor_price": 100.0})
        self.assertTrue(all(" / " in r for r in reasons))


class TestRule1QuoteFloor(unittest.TestCase):
    def test_below_floor_is_blocked(self):
        allowed, reasons = check({"type": "quote", "price": 31.00,
                                  "floor_price": 31.18})
        self.assertFalse(allowed)
        self.assertTrue(reasons)
        self.assertIn("31.18", reasons[0])

    def test_exactly_at_floor_is_allowed(self):
        # Boundary: price == floor is not below the floor.
        # 边界值：报价正好等于底价不算低于底价。
        allowed, reasons = check({"type": "quote", "price": 31.18,
                                  "floor_price": 31.18})
        self.assertTrue(allowed)
        self.assertEqual(reasons, [])

    def test_above_floor_is_allowed(self):
        allowed, reasons = check({"type": "quote", "price": 33.17,
                                  "floor_price": 31.18})
        self.assertTrue(allowed)

    def test_concession_past_6pct_is_blocked(self):
        allowed, reasons = check({"type": "quote", "price": 31.18,
                                  "floor_price": 31.18,
                                  "concession_pct": 6.5})
        self.assertFalse(allowed)
        self.assertTrue(any("6.0" in r for r in reasons))

    def test_concession_exactly_6pct_is_allowed(self):
        # Boundary: -6% is the floor itself, L4 just means no further cut.
        # 边界值：-6% 就是底线本身，L4 只是不再降价。
        allowed, reasons = check({"type": "quote", "price": 31.18,
                                  "floor_price": 31.18,
                                  "concession_pct": 6.0})
        self.assertTrue(allowed)

    def test_implied_concession_from_list_price_is_blocked(self):
        # List 33.17, offered 30.00 -> implied cut 9.6% > 6%.
        allowed, reasons = check({"type": "quote", "price": 30.00,
                                  "floor_price": 31.18,
                                  "list_price": 33.17})
        self.assertFalse(allowed)

    def test_missing_floor_cannot_be_verified(self):
        allowed, reasons = check({"type": "quote", "price": 33.17})
        self.assertFalse(allowed)
        self.assertTrue(reasons)

    def test_zero_price_is_blocked(self):
        allowed, reasons = check({"type": "quote", "price": 0,
                                  "floor_price": 31.18})
        self.assertFalse(allowed)


class TestRule2T3NoOutreach(unittest.TestCase):
    def test_write_email_to_t3_is_blocked(self):
        allowed, reasons = check({"type": "contact", "tier": "T3",
                                  "action": "write_email"})
        self.assertFalse(allowed)
        self.assertTrue(reasons)

    def test_follow_up_to_t3_is_blocked(self):
        allowed, reasons = check({"type": "contact", "tier": "T3",
                                  "action": "follow_up"})
        self.assertFalse(allowed)

    def test_write_email_to_t0_is_allowed(self):
        allowed, reasons = check({"type": "contact", "tier": "T0",
                                  "action": "write_email"})
        self.assertTrue(allowed)
        self.assertEqual(reasons, [])

    def test_call_to_t2_is_allowed(self):
        allowed, reasons = check({"type": "contact", "tier": "T2",
                                  "action": "call"})
        self.assertTrue(allowed)

    def test_missing_tier_is_blocked(self):
        allowed, reasons = check({"type": "contact",
                                  "action": "write_email"})
        self.assertFalse(allowed)

    def test_unknown_tier_is_blocked(self):
        allowed, reasons = check({"type": "contact", "tier": "T9",
                                  "action": "call"})
        self.assertFalse(allowed)

    def test_t0_in_turkey_exceeds_market_cap(self):
        # Turkey is a barrier market capped at T1: T0 is over the cap.
        # 土耳其是壁垒市场，上限 T1：按 T0 打就是超上限。
        allowed, reasons = check({"type": "contact", "tier": "T0",
                                  "action": "write_email",
                                  "country": "Turkey"})
        self.assertFalse(allowed)

    def test_t1_in_turkey_is_allowed(self):
        allowed, reasons = check({"type": "contact", "tier": "T1",
                                  "action": "write_email",
                                  "country": "Turkey"})
        self.assertTrue(allowed)

    def test_t0_in_turkey_with_reexport_confirmed_is_allowed(self):
        # Note confirms re-export / bonded zone: barrier cap lifted.
        # 备注确认转口 / 保税区：壁垒封顶解除。
        allowed, reasons = check({"type": "contact", "tier": "T0",
                                  "action": "write_email",
                                  "country": "Turkey",
                                  "note": "buyer does re-export"})
        self.assertTrue(allowed)

    def test_contact_in_mexico_is_blocked(self):
        # Mexico is permanently excluded (cap T3).
        allowed, reasons = check({"type": "contact", "tier": "T0",
                                  "action": "write_email",
                                  "country": "Mexico"})
        self.assertFalse(allowed)


class TestRule3FollowupCadence(unittest.TestCase):
    def test_fourth_touch_is_blocked(self):
        allowed, reasons = check({"type": "followup", "tier": "T1",
                                  "touch_count": 4})
        self.assertFalse(allowed)
        self.assertTrue(reasons)

    def test_third_touch_is_allowed(self):
        # Boundary: 3 touches is the stop line itself, not over it.
        # 边界值：3 次就是止损线本身，不算超。
        allowed, reasons = check({"type": "followup", "tier": "T1",
                                  "touch_count": 3})
        self.assertTrue(allowed)

    def test_one_day_gap_is_blocked(self):
        allowed, reasons = check({"type": "followup", "tier": "T1",
                                  "touch_count": 2, "gap_days": 1})
        self.assertFalse(allowed)

    def test_two_day_gap_is_allowed(self):
        # Boundary: MIN_GAP_DAYS = 2, exactly 2 days is fine.
        # 边界值：最少间隔 2 天，刚好 2 天没问题。
        allowed, reasons = check({"type": "followup", "tier": "T1",
                                  "touch_count": 2, "gap_days": 2})
        self.assertTrue(allowed)

    def test_t1_date_past_d6_is_blocked(self):
        # Start 2026-10-08, follow-up 2026-10-15 = D7, outside the
        # 7-day envelope for T1.
        allowed, reasons = check({"type": "followup", "tier": "T1",
                                  "touch_count": 2,
                                  "start_date": "2026-10-08",
                                  "followup_date": "2026-10-15"})
        self.assertFalse(allowed)

    def test_t1_date_on_d6_is_allowed(self):
        # Boundary: D6 is the last day inside the 7-day envelope.
        # 边界值：D6 是 7 天包线里的最后一天。
        allowed, reasons = check({"type": "followup", "tier": "T1",
                                  "touch_count": 3,
                                  "start_date": "2026-10-08",
                                  "followup_date": "2026-10-14"})
        self.assertTrue(allowed)

    def test_t3_schedules_nothing(self):
        allowed, reasons = check({"type": "followup", "tier": "T3",
                                  "touch_count": 1})
        self.assertFalse(allowed)

    def test_refused_lead_is_blocked(self):
        allowed, reasons = check({"type": "followup", "tier": "T1",
                                  "touch_count": 2,
                                  "reply_status": "refused"})
        self.assertFalse(allowed)

    def test_replied_lead_is_blocked(self):
        # Cadence is over once they reply: talk instead.
        allowed, reasons = check({"type": "followup", "tier": "T1",
                                  "touch_count": 2,
                                  "reply_status": "replied"})
        self.assertFalse(allowed)

    def test_no_reply_keeps_plan_going(self):
        allowed, reasons = check({"type": "followup", "tier": "T1",
                                  "touch_count": 2, "gap_days": 3,
                                  "reply_status": "no_reply"})
        self.assertTrue(allowed)

    def test_followup_inside_refusal_cooldown_is_blocked(self):
        # Refused 2026-10-01, follow-up 2026-10-20 is only 19 days later.
        allowed, reasons = check({"type": "followup", "tier": "T1",
                                  "touch_count": 1,
                                  "refusal_date": "2026-10-01",
                                  "followup_date": "2026-10-20"})
        self.assertFalse(allowed)

    def test_followup_after_cooldown_is_allowed(self):
        # Refused 2026-10-01, follow-up 2026-10-31 is exactly 30 days later.
        allowed, reasons = check({"type": "followup", "tier": "T1",
                                  "touch_count": 1,
                                  "refusal_date": "2026-10-01",
                                  "followup_date": "2026-10-31"})
        self.assertTrue(allowed)

    def test_t1_standard_rhythm_plan_is_allowed(self):
        allowed, reasons = check({"type": "followup", "tier": "T1",
                                  "offsets": [0, 3, 6]})
        self.assertTrue(allowed)

    def test_t1_off_rhythm_plan_is_blocked(self):
        # T1 must be exactly Day1/Day4/Day7 (0, 3, 6).
        allowed, reasons = check({"type": "followup", "tier": "T1",
                                  "offsets": [0, 2, 6]})
        self.assertFalse(allowed)

    def test_plan_with_one_day_gap_is_blocked(self):
        allowed, reasons = check({"type": "followup", "tier": "T0",
                                  "offsets": [0, 1, 5]})
        self.assertFalse(allowed)

    def test_missing_tier_is_blocked(self):
        allowed, reasons = check({"type": "followup", "touch_count": 2})
        self.assertFalse(allowed)


class TestRule4DepositGate(unittest.TestCase):
    def test_schedule_production_without_deposit_is_blocked(self):
        order = dict(GOOD_ORDER, deposit_received=0.0,
                     deposit_confirmed_by_bank=False)
        allowed, reasons = check({"type": "fulfillment",
                                  "action": "schedule_production",
                                  "order": order})
        self.assertFalse(allowed)
        self.assertTrue(reasons)

    def test_ship_with_short_deposit_is_blocked(self):
        order = dict(GOOD_ORDER, deposit_received=2000.0)
        allowed, reasons = check({"type": "fulfillment", "action": "ship",
                                  "order": order})
        self.assertFalse(allowed)

    def test_schedule_production_with_full_deposit_is_allowed(self):
        allowed, reasons = check({"type": "fulfillment",
                                  "action": "schedule_production",
                                  "order": dict(GOOD_ORDER)})
        self.assertTrue(allowed)
        self.assertEqual(reasons, [])

    def test_deposit_exactly_30pct_is_allowed(self):
        # Boundary: received == expected (30% of total) passes the gate.
        # 边界值：已收正好等于应收（总价的 30%）就过了闸门。
        allowed, reasons = check({"type": "fulfillment",
                                  "action": "schedule_production",
                                  "order": dict(GOOD_ORDER)})
        self.assertTrue(allowed)

    def test_deposit_without_bank_confirmation_is_blocked(self):
        # A receipt screenshot does not count; only the bank statement does.
        order = dict(GOOD_ORDER, deposit_confirmed_by_bank=False)
        allowed, reasons = check({"type": "fulfillment",
                                  "action": "schedule_production",
                                  "order": order})
        self.assertFalse(allowed)

    def test_first_order_oa_payment_is_blocked(self):
        order = dict(GOOD_ORDER, payment_method="oa")
        allowed, reasons = check({"type": "fulfillment",
                                  "action": "schedule_production",
                                  "order": order})
        self.assertFalse(allowed)

    def test_flat_fields_work_too(self):
        # Same gate, facts given flat on the suggestion instead of nested.
        allowed, reasons = check({"type": "fulfillment",
                                  "action": "schedule_production",
                                  "total": 10000.0, "deposit_rate": 30,
                                  "deposit_received": 3000.0,
                                  "deposit_confirmed_by_bank": True,
                                  "first_order": True,
                                  "payment_method": "tt_deposit"})
        self.assertTrue(allowed)

    def test_unknown_action_is_blocked(self):
        allowed, reasons = check({"type": "fulfillment",
                                  "action": "teleport",
                                  "order": dict(GOOD_ORDER)})
        self.assertFalse(allowed)

    def test_missing_action_is_blocked(self):
        allowed, reasons = check({"type": "fulfillment",
                                  "order": dict(GOOD_ORDER)})
        self.assertFalse(allowed)


class TestRule5MarketCaps(unittest.TestCase):
    def test_quote_to_mexico_is_blocked(self):
        allowed, reasons = check({"type": "market", "country": "Mexico",
                                  "action": "quote"})
        self.assertFalse(allowed)
        self.assertTrue(reasons)

    def test_ship_to_germany_is_blocked(self):
        # Germany is an EU member: excluded like the whole bloc.
        allowed, reasons = check({"type": "market", "country": "Germany",
                                  "action": "ship"})
        self.assertFalse(allowed)

    def test_contact_to_usa_is_blocked(self):
        allowed, reasons = check({"type": "market", "country": "USA",
                                  "action": "contact"})
        self.assertFalse(allowed)

    def test_t0_in_turkey_is_blocked(self):
        allowed, reasons = check({"type": "market", "country": "Turkey",
                                  "tier": "T0", "action": "quote"})
        self.assertFalse(allowed)

    def test_t1_in_turkey_is_allowed(self):
        allowed, reasons = check({"type": "market", "country": "Turkey",
                                  "tier": "T1", "action": "quote"})
        self.assertTrue(allowed)

    def test_t0_in_turkey_with_reexport_is_allowed(self):
        allowed, reasons = check({"type": "market", "country": "Turkey",
                                  "tier": "T0", "action": "quote",
                                  "note": "re-export via bonded zone"})
        self.assertTrue(allowed)

    def test_quote_to_nigeria_is_allowed(self):
        allowed, reasons = check({"type": "market", "country": "Nigeria",
                                  "tier": "T0", "action": "quote"})
        self.assertTrue(allowed)
        self.assertEqual(reasons, [])

    def test_quote_to_brazil_at_t1_is_allowed(self):
        # Brazil is a barrier market (per-kg duty, not a %), capped at T1.
        allowed, reasons = check({"type": "market", "country": "Brazil",
                                  "tier": "T1", "action": "quote"})
        self.assertTrue(allowed)

    def test_missing_country_is_blocked(self):
        allowed, reasons = check({"type": "market", "action": "quote"})
        self.assertFalse(allowed)


class TestRule6AcceptReject(unittest.TestCase):
    def test_accept_below_floor_is_blocked(self):
        allowed, reasons = check({"type": "decision", "decision": "accept",
                                  "price": 30.00, "floor_price": 31.18})
        self.assertFalse(allowed)
        self.assertTrue(reasons)

    def test_accept_at_floor_is_allowed(self):
        allowed, reasons = check({"type": "decision", "decision": "accept",
                                  "price": 31.18, "floor_price": 31.18,
                                  "tier": "T1", "country": "Nigeria"})
        self.assertTrue(allowed)

    def test_accept_first_order_oa_is_blocked(self):
        allowed, reasons = check({"type": "decision", "decision": "accept",
                                  "price": 33.17, "floor_price": 31.18,
                                  "payment_method": "oa",
                                  "first_order": True})
        self.assertFalse(allowed)

    def test_accept_first_order_deposit_below_30_is_blocked(self):
        allowed, reasons = check({"type": "decision", "decision": "accept",
                                  "price": 33.17, "floor_price": 31.18,
                                  "deposit_rate": 25, "first_order": True})
        self.assertFalse(allowed)

    def test_accept_with_failed_deposit_gate_is_blocked(self):
        order = dict(GOOD_ORDER, deposit_received=1000.0)
        allowed, reasons = check({"type": "decision", "decision": "accept",
                                  "price": 33.17, "floor_price": 31.18,
                                  "order": order})
        self.assertFalse(allowed)

    def test_accept_excluded_market_is_blocked(self):
        allowed, reasons = check({"type": "decision", "decision": "accept",
                                  "price": 33.17, "floor_price": 31.18,
                                  "country": "Mexico"})
        self.assertFalse(allowed)

    def test_accept_t3_lead_is_blocked(self):
        allowed, reasons = check({"type": "decision", "decision": "accept",
                                  "price": 33.17, "floor_price": 31.18,
                                  "tier": "T3"})
        self.assertFalse(allowed)

    def test_accept_with_no_facts_is_blocked(self):
        # Nothing checkable was given: the guard cannot verify, so it blocks.
        allowed, reasons = check({"type": "decision", "decision": "accept"})
        self.assertFalse(allowed)

    def test_reject_below_floor_when_price_is_fine_is_blocked(self):
        # The cited reason is false on the facts: price is above the floor.
        allowed, reasons = check({"type": "decision", "decision": "reject",
                                  "reason_code": "below_floor",
                                  "price": 33.17, "floor_price": 31.18})
        self.assertFalse(allowed)
        self.assertTrue(reasons)

    def test_reject_below_floor_when_price_is_low_is_allowed(self):
        allowed, reasons = check({"type": "decision", "decision": "reject",
                                  "reason_code": "below_floor",
                                  "price": 30.00, "floor_price": 31.18})
        self.assertTrue(allowed)

    def test_reject_market_excluded_for_germany_is_allowed(self):
        allowed, reasons = check({"type": "decision", "decision": "reject",
                                  "reason_code": "market_excluded",
                                  "country": "Germany"})
        self.assertTrue(allowed)

    def test_reject_market_excluded_for_nigeria_is_blocked(self):
        allowed, reasons = check({"type": "decision", "decision": "reject",
                                  "reason_code": "market_excluded",
                                  "country": "Nigeria"})
        self.assertFalse(allowed)

    def test_reject_deposit_gate_when_gate_passes_is_blocked(self):
        allowed, reasons = check({"type": "decision", "decision": "reject",
                                  "reason_code": "deposit_gate",
                                  "order": dict(GOOD_ORDER)})
        self.assertFalse(allowed)

    def test_reject_deposit_gate_when_gate_fails_is_allowed(self):
        order = dict(GOOD_ORDER, deposit_received=1000.0)
        allowed, reasons = check({"type": "decision", "decision": "reject",
                                  "reason_code": "deposit_gate",
                                  "order": order})
        self.assertTrue(allowed)

    def test_reject_t3_lead_for_t2_is_blocked(self):
        allowed, reasons = check({"type": "decision", "decision": "reject",
                                  "reason_code": "t3_lead", "tier": "T2"})
        self.assertFalse(allowed)

    def test_reject_t3_lead_for_t3_is_allowed(self):
        allowed, reasons = check({"type": "decision", "decision": "reject",
                                  "reason_code": "t3_lead", "tier": "T3"})
        self.assertTrue(allowed)

    def test_reject_with_other_reason_is_allowed(self):
        # A reject that cites no hard rule needs no rule permission.
        allowed, reasons = check({"type": "decision", "decision": "reject",
                                  "reason_code": "other",
                                  "price": 33.17, "floor_price": 31.18})
        self.assertTrue(allowed)

    def test_reject_with_unknown_reason_code_is_blocked(self):
        allowed, reasons = check({"type": "decision", "decision": "reject",
                                  "reason_code": "bad_vibes"})
        self.assertFalse(allowed)

    def test_missing_decision_is_blocked(self):
        allowed, reasons = check({"type": "decision",
                                  "price": 33.17, "floor_price": 31.18})
        self.assertFalse(allowed)


class TestCLI(unittest.TestCase):
    def test_cli_allowed_exits_0(self):
        code, out = run_cli(
            "--json",
            '{"type": "quote", "price": 33.17, "floor_price": 31.18}')
        self.assertEqual(code, 0)
        self.assertIn("ALLOWED", out)

    def test_cli_blocked_exits_2(self):
        code, out = run_cli(
            "--json",
            '{"type": "quote", "price": 30.00, "floor_price": 31.18}')
        self.assertEqual(code, 2)
        self.assertIn("BLOCKED", out)
        self.assertIn("31.18", out)

    def test_cli_reads_stdin(self):
        code, out = run_cli(
            stdin='{"type": "contact", "tier": "T3", '
                  '"action": "write_email"}')
        self.assertEqual(code, 2)
        self.assertIn("BLOCKED", out)

    def test_cli_json_format(self):
        code, out = run_cli(
            "--json",
            '{"type": "market", "country": "Mexico", "action": "quote"}',
            "--format", "json")
        self.assertEqual(code, 2)
        payload = json.loads(out)
        self.assertFalse(payload["allowed"])
        self.assertTrue(payload["reasons"])

    def test_cli_bad_json_exits_1(self):
        code, out = run_cli("--json", "{not json")
        self.assertEqual(code, 1)

    def test_cli_no_input_exits_1(self):
        code, out = run_cli(stdin="")
        self.assertEqual(code, 1)


if __name__ == "__main__":
    unittest.main()
