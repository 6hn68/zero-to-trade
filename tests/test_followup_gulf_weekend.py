"""Per-country Gulf weekends for followup_plan.py, and JS↔Python parity.
按国家区分的海湾周末（followup_plan.py），以及网页 JS 与 Python 结果一致。

Sources / 出处: docs/market-culture.md — UAE government Sat+Sun since
2022-01-01, Friday mornings only (S2); Saudi government Fri+Sat (S5);
Qatar Fri+Sat (S8). Kuwait / Bahrain / Oman have no reliable source, so
they stay on the default "gcc" market (Fri+Sat).
"""
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "scripts"))

import followup_plan as fp  # noqa: E402


class TestGulfWeekendPython(unittest.TestCase):

    def test_uae_weekend_is_sat_sun(self):
        self.assertEqual(tuple(fp.MARKETS["uae"]["weekend"]), (5, 6))

    def test_saudi_and_qatar_weekend_is_fri_sat(self):
        for m in ("saudi", "qatar", "gcc"):
            with self.subTest(market=m):
                self.assertEqual(tuple(fp.MARKETS[m]["weekend"]), (4, 5))

    def test_uae_friday_is_workday_but_marked_half_day(self):
        # 2026-10-09 is a Friday. T0 D0 lands on it.
        rows = fp.build_plan("T0", "2026-10-09", market="uae",
                             avoid_weekend=True)
        self.assertEqual(rows[0]["date"], "2026-10-09")
        self.assertEqual(rows[0]["weekday"], "五")
        self.assertIn("半", rows[0]["timing_note"])
        self.assertNotIn("顺延", rows[0]["timing_note"])

    def test_uae_saturday_is_shifted_to_monday(self):
        # 2026-10-10 is a Saturday: UAE weekend -> Monday 2026-10-12.
        rows = fp.build_plan("T0", "2026-10-10", market="uae",
                             avoid_weekend=True)
        self.assertEqual(rows[0]["date"], "2026-10-12")
        self.assertIn("已顺延 2 天", rows[0]["timing_note"])

    def test_saudi_friday_is_weekend(self):
        # Friday 2026-10-09 is weekend in Saudi -> shifted to Sunday 10-11.
        rows = fp.build_plan("T0", "2026-10-09", market="saudi",
                             avoid_weekend=True)
        self.assertEqual(rows[0]["date"], "2026-10-11")
        self.assertIn("已顺延 2 天", rows[0]["timing_note"])

    def test_saudi_sunday_is_workday(self):
        rows = fp.build_plan("T0", "2026-10-11", market="saudi")
        self.assertEqual(rows[0]["date"], "2026-10-11")
        self.assertEqual(rows[0]["timing_note"], "")

    def test_gcc_unchanged(self):
        rows = fp.build_plan("T0", "2026-10-09", market="gcc",
                             avoid_weekend=True)
        self.assertEqual(rows[0]["date"], "2026-10-11")
        self.assertEqual(fp.holiday_advisory("gcc"), fp.HOLIDAY_ADVISORY)
        self.assertEqual(fp.holiday_advisory("generic"), fp.HOLIDAY_ADVISORY)

    def test_uae_advisory_drops_sunday_to_thursday_line(self):
        adv = fp.holiday_advisory("uae")
        self.assertEqual(len(adv), len(fp.HOLIDAY_ADVISORY))
        self.assertNotIn("周日至周四", adv[0])
        self.assertIn("周六+周日", adv[0])

    def test_cli_uae_runs(self):
        proc = subprocess.run(
            [sys.executable, str(REPO_ROOT / "scripts" / "followup_plan.py"),
             "--tier", "T1", "--start", "2026-10-09", "--market", "uae",
             "--avoid-weekend"],
            capture_output=True, text=True, timeout=60)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("阿联酋", proc.stdout)
        self.assertIn("周六 + 周日", proc.stdout)


NODE_DRIVER = r"""
"use strict";
var fs = require("fs");
var input = JSON.parse(fs.readFileSync(0, "utf-8"));
var html = fs.readFileSync(input.html, "utf-8");
var m = html.match(/<script>\n\/\* zero-to-trade core rules[\s\S]*?\n<\/script>/);
if (!m) { console.error("ZTT script block not found"); process.exit(2); }
var code = m[0].replace(/^<script>\n/, "").replace(/\n<\/script>$/, "");
var mod = { exports: {} };
new Function("module", "exports", code)(mod, mod.exports);
var Z = mod.exports;
var out = input.cases.map(function (c) {
  return Z.buildPlan(c[0], c[1], null, c[2], c[3]).map(function (r) {
    return [r.date, r.weekday, r.timing_note, r.gap_days];
  });
});
console.log(JSON.stringify(out));
"""


@unittest.skipUnless(shutil.which("node"), "node not on PATH: live JS diff skipped")
class TestGulfWeekendJsMatchesPython(unittest.TestCase):

    def test_all_markets_all_tiers_match(self):
        markets = ["gcc", "uae", "saudi", "qatar", "generic"]
        starts = ["2026-10-%02d" % d for d in range(5, 19)]
        cases = [[t, s, m, aw] for t in ("T0", "T1", "T2", "T3")
                 for s in starts for m in markets for aw in (False, True)]
        with tempfile.TemporaryDirectory() as tmp:
            driver = Path(tmp) / "drv.js"
            driver.write_text(NODE_DRIVER, encoding="utf-8")
            proc = subprocess.run(
                ["node", str(driver)],
                input=json.dumps({"html": str(REPO_ROOT / "index.html"),
                                  "cases": cases}),
                capture_output=True, text=True, timeout=120)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        js = json.loads(proc.stdout)
        for case, got in zip(cases, js):
            want = [[r["date"], r["weekday"], r["timing_note"], r["gap_days"]]
                    for r in fp.build_plan(case[0], case[1], market=case[2],
                                           avoid_weekend=case[3])]
            with self.subTest(case=case):
                self.assertEqual(got, want)

    def test_web_dropdown_lists_country_markets(self):
        html = (REPO_ROOT / "index.html").read_text(encoding="utf-8")
        for v in ("gcc", "uae", "saudi", "qatar", "generic"):
            self.assertIn('<option value="%s"' % v, html)


if __name__ == "__main__":
    unittest.main()
