#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Tests for scripts/learn_weights.py - learn lead-score weights from deals.

Run: python3 -m unittest discover -s tests -v   (from the repo root)

All data here is fictional. Company names carry the 【示例】 prefix and
emails use the reserved sample.example domain.
"""

import csv
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "scripts"))

import learn_weights as lw  # noqa: E402
import lead_score as ls  # noqa: E402

HEADER = ["company", "country", "product", "source", "email", "phone",
          "years", "contact", "note", "deal"]


def row(deal, **overrides):
    """One fictional history row; override fields to shape the signal."""
    base = {"company": "【示例】海湾轮胎贸易", "country": "Saudi Arabia",
            "product": "TBR 12.00R20", "source": "referral",
            "email": "demo01@sample.example", "phone": "+000 00 000 0000",
            "years": "12", "contact": "purchasing manager",
            "note": "Annual RFQ for truck tyres, 40HQ container regular",
            "deal": str(deal)}
    base.update(overrides)
    return base


def write_csv(rows, header=HEADER):
    tmp = tempfile.NamedTemporaryFile("w", suffix=".csv", delete=False,
                                      encoding="utf-8", newline="")
    writer = csv.DictWriter(tmp, fieldnames=header)
    writer.writeheader()
    for r in rows:
        writer.writerow({k: r.get(k, "") for k in header})
    tmp.close()
    return tmp.name


def run_cli(*args):
    return subprocess.run([sys.executable, str(REPO_ROOT / "scripts" / "learn_weights.py"),
                           *[str(a) for a in args]],
                          capture_output=True, text=True, cwd=str(REPO_ROOT))


def leaf(result, group, key):
    for item in result["leaves"]:
        if item["group"] == group and item["key"] == key:
            return item
    raise AssertionError("leaf %s/%s not found" % (group, key))


class TestLearnDirection(unittest.TestCase):
    """Weights move the way the data points: up for won-heavy, down for lost-heavy."""

    def test_referral_up_search_down(self):
        won = [row(1, source="referral") for _ in range(5)]
        lost = [row(0, source="search", email="", phone="+000 00 000 0000",
                    note="Asked about price", contact="", product="spare parts",
                    years="2") for _ in range(5)]
        # One lost referral so the leaf is not all-or-nothing on either side.
        lost.append(row(0, source="referral", email="demo02@sample.example",
                        note="Sent quotation, no reply", contact="",
                        product="spare parts", years="2"))
        result = lw.learn(won + lost)
        self.assertGreater(leaf(result, "SOURCE_W", "referral")["suggested"],
                           ls.SOURCE_W["referral"])
        self.assertLess(leaf(result, "SOURCE_W", "search")["suggested"],
                        ls.SOURCE_W["search"])
        self.assertEqual(leaf(result, "SOURCE_W", "referral")["direction"], "上调")
        self.assertEqual(leaf(result, "SOURCE_W", "search")["direction"], "下调")

    def test_email_phone_up_email_only_down(self):
        won = [row(1) for _ in range(4)]  # email + phone, referral, RFQ
        lost = [row(0, email="demo02@sample.example", phone="",
                    note="Asked about price", contact="", product="spare parts",
                    years="2") for _ in range(4)]
        result = lw.learn(won + lost)
        self.assertGreater(leaf(result, "CONTACT_W", "email_phone")["suggested"],
                           ls.CONTACT_W["email_phone"])
        self.assertLess(leaf(result, "CONTACT_W", "email_only")["suggested"],
                        ls.CONTACT_W["email_only"])

    def test_signal_up_when_only_won_have_it(self):
        won = [row(1) for _ in range(3)]
        lost = [row(0, note="Asked about price", contact="",
                    product="spare parts") for _ in range(3)]
        result = lw.learn(won + lost)
        rfq = leaf(result, "SIGNAL_W", "采购/求购信号")
        self.assertGreater(rfq["suggested"], ls.SIGNAL_W["采购/求购信号"])
        # RFQ appears in every won row and no lost row: diff is 1.0, so the
        # suggestion hits the 2x clamp exactly.
        self.assertEqual(rfq["suggested"], 2 * ls.SIGNAL_W["采购/求购信号"])

    def test_suggested_stays_within_zero_to_two_x(self):
        won = [row(1, source="referral") for _ in range(6)]
        lost = [row(0, source="search", email="", phone="+000 00 000 0000",
                    note="Asked about price", contact="", product="spare parts",
                    years="2") for _ in range(6)]
        result = lw.learn(won + lost)
        for item in result["leaves"]:
            self.assertGreaterEqual(item["suggested"], 0)
            self.assertLessEqual(item["suggested"], 2 * item["current"])

    def test_leaf_never_seen_keeps_current_weight(self):
        # No row mentions WhatsApp and no row is under 1 year old: both
        # leaves keep their current weight with a note, and nothing crashes.
        won = [row(1) for _ in range(2)]
        lost = [row(0, note="Asked about price", contact="",
                    product="spare parts", years="2") for _ in range(2)]
        result = lw.learn(won + lost)
        wa = leaf(result, "CONTACT_W", "wa_bonus")
        self.assertEqual(wa["suggested"], ls.CONTACT_W["wa_bonus"])
        self.assertIn("没出现过", wa["note"])
        young = leaf(result, "MATURITY_W", "成立不足 1 年/未知")
        self.assertEqual(young["suggested"], 0)
        self.assertIn("没出现过", young["note"])


class TestLearnBoundaries(unittest.TestCase):
    """Bad data exits cleanly (exit 2, plain message, no traceback)."""

    def test_empty_csv_clean_error(self):
        path = write_csv([])
        proc = run_cli(path)
        self.assertEqual(proc.returncode, 2)
        self.assertNotIn("Traceback", proc.stderr)
        self.assertIn("错误", proc.stderr)
        self.assertIn("一行数据都没有", proc.stderr)

    def test_only_won_clean_error(self):
        path = write_csv([row(1) for _ in range(3)])
        proc = run_cli(path)
        self.assertEqual(proc.returncode, 2)
        self.assertNotIn("Traceback", proc.stderr)
        self.assertIn("只有成交、没有未成交", proc.stderr)

    def test_only_lost_clean_error(self):
        path = write_csv([row(0) for _ in range(3)])
        proc = run_cli(path)
        self.assertEqual(proc.returncode, 2)
        self.assertNotIn("Traceback", proc.stderr)
        self.assertIn("只有未成交、没有成交", proc.stderr)

    def test_missing_deal_column_clean_error(self):
        path = write_csv([row(1), row(0)], header=HEADER[:-1])
        proc = run_cli(path)
        self.assertEqual(proc.returncode, 2)
        self.assertNotIn("Traceback", proc.stderr)
        self.assertIn("缺成交结果列", proc.stderr)

    def test_bad_deal_value_clean_error(self):
        bad = row(0)
        bad["deal"] = "maybe"
        path = write_csv([row(1), bad])
        proc = run_cli(path)
        self.assertEqual(proc.returncode, 2)
        self.assertNotIn("Traceback", proc.stderr)
        self.assertIn("成交结果列写错了", proc.stderr)

    def test_all_empty_column_clean_error(self):
        # Nobody left a phone number in the whole file: the phone dimension
        # cannot be learned, so the run stops instead of guessing.
        rows = [row(1, phone=""), row(0, phone="", email="demo02@sample.example",
                     note="Asked about price", contact="",
                     product="spare parts", years="2")]
        path = write_csv(rows)
        proc = run_cli(path)
        self.assertEqual(proc.returncode, 2)
        self.assertNotIn("Traceback", proc.stderr)
        self.assertIn("phone", proc.stderr)
        self.assertIn("全空", proc.stderr)

    def test_missing_file_clean_error(self):
        proc = run_cli("no_such_file.csv")
        self.assertEqual(proc.returncode, 2)
        self.assertNotIn("Traceback", proc.stderr)
        self.assertIn("找不到文件", proc.stderr)

    def test_empty_json_clean_error(self):
        tmp = tempfile.NamedTemporaryFile("w", suffix=".json", delete=False,
                                          encoding="utf-8")
        tmp.write("[]")
        tmp.close()
        proc = run_cli(tmp.name)
        self.assertEqual(proc.returncode, 2)
        self.assertNotIn("Traceback", proc.stderr)


class TestLearnCliAndExample(unittest.TestCase):
    """The shipped example runs end to end and the JSON format works."""

    def test_example_csv_runs_and_moves_weights(self):
        proc = run_cli("examples/learn_weights_example.csv")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("转介绍", proc.stdout)
        self.assertIn("建议权重 JSON", proc.stdout)
        payload = json.loads(proc.stdout.split("--- 建议权重 JSON ---")[1])
        self.assertEqual(payload["total"], 24)
        self.assertEqual(payload["won"], 12)
        self.assertEqual(payload["lost"], 12)
        suggested = payload["suggested_weights"]
        self.assertGreater(suggested["SOURCE_W"]["referral"],
                           ls.SOURCE_W["referral"])
        self.assertLess(suggested["SOURCE_W"]["search"], ls.SOURCE_W["search"])
        self.assertGreater(suggested["CONTACT_W"]["email_phone"],
                           ls.CONTACT_W["email_phone"])
        self.assertGreater(suggested["SIGNAL_W"]["采购/求购信号"],
                           ls.SIGNAL_W["采购/求购信号"])
        self.assertGreater(suggested["MATURITY_W"]["成立 10 年以上"],
                           ls.MATURITY_W["成立 10 年以上"])
        # The suggestion must not change the live defaults.
        self.assertEqual(ls.SOURCE_W["referral"], 30)
        self.assertEqual(ls.CONTACT_W["email_phone"], 40)

    def test_json_format_prints_only_json(self):
        proc = run_cli("examples/learn_weights_example.csv", "--format", "json")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        payload = json.loads(proc.stdout)
        self.assertEqual(payload["total"], 24)
        self.assertIn("explanations", payload)
        self.assertIn("leaves", payload)

    def test_json_input_file(self):
        rows = [row(1), row(1),
                row(0, note="Asked about price", contact="",
                    product="spare parts", years="2")]
        tmp = tempfile.NamedTemporaryFile("w", suffix=".json", delete=False,
                                          encoding="utf-8")
        json.dump(rows, tmp, ensure_ascii=False)
        tmp.close()
        proc = run_cli(tmp.name, "--format", "json")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(json.loads(proc.stdout)["total"], 3)

    def test_out_writes_json_file(self):
        out = tempfile.NamedTemporaryFile("w", suffix=".json", delete=False)
        out.close()
        proc = run_cli("examples/learn_weights_example.csv",
                       "--format", "json", "--out", out.name)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("已写入", proc.stdout)
        with open(out.name, encoding="utf-8") as f:
            self.assertEqual(json.load(f)["total"], 24)

    def test_help_lists_input_algorithm_output(self):
        proc = run_cli("--help")
        self.assertEqual(proc.returncode, 0)
        for phrase in ("输入", "算法一句话", "输出", "learn_weights_example.csv"):
            self.assertIn(phrase, proc.stdout)

    def test_small_sample_warns_but_runs(self):
        path = write_csv([row(1), row(0, note="Asked about price", contact="",
                                 product="spare parts", years="2")])
        proc = run_cli(path)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("样本只有 2 行", proc.stdout)


if __name__ == "__main__":
    unittest.main()
