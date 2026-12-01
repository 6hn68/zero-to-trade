#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Tests for scripts/dedupe_leads.py - lead-list dedupe / merge.

Run: python3 -m unittest discover -s tests -v   (from the repo root)

All company names below are fictional. The real example file is
examples/dedupe_example.csv (fictional too, marked as such in its header).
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

import dedupe_leads as dl  # noqa: E402

HEADER = ["company", "country", "product", "source", "email", "phone",
          "years", "contact", "note"]


def row(company, country="Saudi Arabia", **overrides):
    """One lead row; override any column."""
    base = {"company": company, "country": country, "product": "TBR",
            "source": "search", "email": "", "phone": "", "years": "",
            "contact": "", "note": ""}
    base.update(overrides)
    return base


def write_csv(rows, header=HEADER):
    tmp = tempfile.NamedTemporaryFile("w", suffix=".csv", delete=False,
                                      encoding="utf-8", newline="")
    writer = csv.DictWriter(tmp, fieldnames=header)
    writer.writeheader()
    writer.writerows(rows)
    tmp.close()
    return tmp.name


def write_json(rows):
    tmp = tempfile.NamedTemporaryFile("w", suffix=".json", delete=False,
                                      encoding="utf-8")
    json.dump(rows, tmp, ensure_ascii=False)
    tmp.close()
    return tmp.name


class TestNormalizeCompany(unittest.TestCase):
    def test_case_punctuation_whitespace_variants_equal(self):
        self.assertEqual(
            dl.normalize_company("  Gulf-Star Tire, LLC "),
            dl.normalize_company("gulf star tire"))

    def test_tire_tyre_interchangeable(self):
        self.assertEqual(dl.normalize_company("Blue Ocean Tyres Ltd"),
                         dl.normalize_company("Blue Ocean Tire"))
        self.assertEqual(dl.normalize_company("Gulf Star Tyre Trading"),
                         dl.normalize_company("Gulf Star Tire"))

    def test_legal_suffixes_stripped(self):
        self.assertEqual(dl.normalize_company("Acme Trading Co., Ltd."),
                         "acme")
        self.assertEqual(dl.normalize_company("Acme Ltd"),
                         dl.normalize_company("Acme Inc"))
        self.assertEqual(dl.normalize_company("Acme Company"),
                         dl.normalize_company("Acme"))

    def test_country_suffix_stripped(self):
        self.assertEqual(
            dl.normalize_company("Gulf Star Tire Saudi Arabia",
                                 "Saudi Arabia"),
            "gulf star tire")
        # A bare country word at the end strips even without a country column.
        self.assertEqual(dl.normalize_company("Gulf Star Tire Nigeria"),
                         "gulf star tire")

    def test_different_core_words_stay_different(self):
        self.assertNotEqual(dl.normalize_company("Gulf Star Tire"),
                            dl.normalize_company("Gulf Star Auto"))
        # Numbers are part of the core: "Tire 2" is not "Tire".
        self.assertNotEqual(dl.normalize_company("Gulf Tire 2"),
                            dl.normalize_company("Gulf Tire"))

    def test_suffix_word_in_the_middle_stays(self):
        # Only the END is stripped: "Trading" in the middle is core.
        self.assertEqual(dl.normalize_company("Trading House Tire"),
                         "trading house tire")

    def test_country_aliases_normalise_to_one(self):
        self.assertEqual(dl.normalize_country("UAE"),
                         dl.normalize_country("United Arab Emirates"))
        self.assertEqual(dl.normalize_country("USA"),
                         dl.normalize_country("United States"))


class TestDedupe(unittest.TestCase):
    def test_three_spellings_merge_into_one_with_full_aliases(self):
        rows = [row("Gulf Star Tire Trading LLC"),
                row("GULF STAR TYRE TRADING"),
                row("Gulf Star Tire Co., Ltd.")]
        results, groups, saved = dl.dedupe(rows)
        self.assertEqual(len(results), 1)
        self.assertEqual(groups, 1)
        self.assertEqual(saved, 2)
        kept = results[0]
        # First row is kept as-is, original spelling untouched.
        self.assertEqual(kept["company"], "Gulf Star Tire Trading LLC")
        self.assertEqual(kept["merged_count"], 2)
        self.assertEqual(sorted(kept["aliases"]),
                         ["GULF STAR TYRE TRADING",
                          "Gulf Star Tire Co., Ltd."])

    def test_genuinely_different_companies_do_not_merge(self):
        rows = [row("Gulf Star Tire"),
                row("Gulf Star Auto"),
                row("Delta Parts", country="UAE")]
        results, groups, saved = dl.dedupe(rows)
        self.assertEqual(len(results), 3)
        self.assertEqual(groups, 0)
        self.assertEqual(saved, 0)

    def test_same_name_different_country_does_not_merge(self):
        # Same name in two countries may be two companies (or two
        # branches) — the script cannot tell, so it leaves both alone.
        rows = [row("Gulf Star Tire", country="Saudi Arabia"),
                row("Gulf Star Tire", country="UAE")]
        results, groups, saved = dl.dedupe(rows)
        self.assertEqual(len(results), 2)
        self.assertEqual(groups, 0)
        self.assertEqual(saved, 0)

    def test_missing_country_merges_and_fills_country(self):
        # No country on one side: merge, and the kept row takes the
        # country from the merged row when its own is blank.
        rows = [row("Gulf Star Tire", country=""),
                row("GULF STAR TYRE", country="Saudi Arabia")]
        results, groups, saved = dl.dedupe(rows)
        self.assertEqual(len(results), 1)
        self.assertEqual(groups, 1)
        self.assertEqual(results[0]["country"], "Saudi Arabia")
        # The other order merges too.
        rows = [row("GULF STAR TYRE", country="Saudi Arabia"),
                row("Gulf Star Tire", country="")]
        results, _groups, _saved = dl.dedupe(rows)
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0]["country"], "Saudi Arabia")

    def test_empty_list_does_not_crash(self):
        results, groups, saved = dl.dedupe([])
        self.assertEqual((results, groups, saved), ([], 0, 0))

    def test_header_only_csv_reads_empty(self):
        path = write_csv([])
        self.assertEqual(dl.read_leads(path), [])
        results, groups, saved = dl.dedupe(dl.read_leads(path))
        self.assertEqual((results, groups, saved), ([], 0, 0))

    def test_empty_file_reads_empty(self):
        tmp = tempfile.NamedTemporaryFile("w", suffix=".csv", delete=False,
                                          encoding="utf-8")
        tmp.close()
        self.assertEqual(dl.read_leads(tmp.name), [])

    def test_rows_without_company_are_skipped(self):
        rows = [row("Gulf Star Tire"), {"company": "", "country": "UAE"},
                {"company": "   ", "country": "UAE"}]
        results, groups, saved = dl.dedupe(rows)
        self.assertEqual(len(results), 1)

    def test_example_file_counts_never_drift(self):
        rows = dl.read_leads(str(REPO_ROOT / "examples"
                                 / "dedupe_example.csv"))
        self.assertEqual(len(rows), 20)
        results, groups, saved = dl.dedupe(rows)
        self.assertEqual(len(results), 14)
        self.assertEqual(groups, 4)
        self.assertEqual(saved, 6)
        gulf = [r for r in results if "Gulf Star Tire Trading LLC"
                in r["company"]]
        self.assertEqual(len(gulf), 1)
        # Both other spellings folded in (exact spellings are asserted
        # on synthetic rows in test_three_spellings_merge_into_one).
        self.assertEqual(gulf[0]["merged_count"], 2)
        self.assertEqual(len(gulf[0]["aliases"]), 2)


class TestDedupeCLI(unittest.TestCase):
    def _run(self, args):
        return subprocess.run(
            [sys.executable, str(REPO_ROOT / "scripts" / "dedupe_leads.py")]
            + args, capture_output=True, text=True, cwd=str(REPO_ROOT))

    def test_cli_writes_csv_and_prints_summary(self):
        path = write_csv([row("Gulf Star Tire Trading LLC"),
                          row("GULF STAR TYRE TRADING"),
                          row("Gulf Star Tire Co., Ltd."),
                          row("Delta Parts", country="UAE")])
        out = tempfile.NamedTemporaryFile("w", suffix=".csv", delete=False,
                                          encoding="utf-8")
        out.close()
        proc = self._run([path, "--out", out.name])
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("合并 1 组", proc.stdout)
        self.assertIn("省了 2 条", proc.stdout)
        self.assertIn("已写入", proc.stdout)
        with open(out.name, encoding="utf-8") as f:
            out_rows = list(csv.DictReader(f))
        self.assertEqual(len(out_rows), 2)
        self.assertEqual(out_rows[0]["aliases"],
                         "GULF STAR TYRE TRADING; Gulf Star Tire Co., Ltd.")
        self.assertEqual(out_rows[0]["merged_count"], "2")
        self.assertEqual(out_rows[1]["merged_count"], "0")

    def test_cli_json_input_round_trip(self):
        path = write_json([{"company": "Gulf Star Tire", "country": "UAE"},
                           {"company": "GULF STAR TYRE",
                            "country": "United Arab Emirates"}])
        out = tempfile.NamedTemporaryFile("w", suffix=".json", delete=False,
                                          encoding="utf-8")
        out.close()
        proc = self._run([path, "--out", out.name])
        self.assertEqual(proc.returncode, 0, proc.stderr)
        with open(out.name, encoding="utf-8") as f:
            payload = json.load(f)
        self.assertEqual(payload["total_in"], 2)
        self.assertEqual(payload["total_out"], 1)
        self.assertEqual(payload["groups_merged"], 1)
        self.assertEqual(payload["rows_saved"], 1)

    def test_cli_missing_company_column_fails_loudly(self):
        path = write_csv([{"name": "Gulf Star Tire", "country": "UAE"}],
                         header=["name", "country"])
        proc = self._run([path])
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("company", proc.stderr + proc.stdout)

    def test_cli_empty_csv_exits_zero(self):
        path = write_csv([])
        proc = self._run([path])
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("输入 0 条", proc.stdout)


if __name__ == "__main__":
    unittest.main()
