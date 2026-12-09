import datetime as dt
import json
import os
import unittest

from tradekit.pi import render, totals

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ORDER = json.load(open(os.path.join(ROOT, "data/order.example.json")))


class PiTest(unittest.TestCase):
    def test_totals_computed_not_trusted(self):
        o = dict(ORDER, total=1)  # a bogus total in the input is ignored
        _, sub, dep = totals(o)
        self.assertAlmostEqual(sub, 120 * 139.17 + 116 * 128.40, places=2)
        self.assertAlmostEqual(dep, round(sub * 0.3, 2))

    def test_render_contains_lines_and_validity(self):
        html = render(ORDER, today=dt.date(2026, 12, 9))
        self.assertIn("PI-2026-0001", html)
        self.assertIn("Valid until 2026-12-24", html)
        self.assertEqual(html.count("<tr><td>"), 2)

    def test_escapes_html(self):
        o = json.loads(json.dumps(ORDER))
        o["buyer"]["name"] = "<script>x</script>"
        self.assertNotIn("<script>", render(o))

    def test_missing_field(self):
        o = dict(ORDER)
        del o["incoterm"]
        with self.assertRaises(ValueError):
            render(o)

    def test_bad_line(self):
        o = json.loads(json.dumps(ORDER))
        o["items"][0]["qty"] = 0
        with self.assertRaises(ValueError):
            render(o)


if __name__ == "__main__":
    unittest.main()
