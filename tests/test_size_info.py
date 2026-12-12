import unittest

from tradekit import sizes


class TestSizeInfo(unittest.TestCase):
    def test_inch_size_dimensions_from_table(self):
        r = sizes.info("12R22.5")
        self.assertEqual((r["width_mm"], r["diameter_mm"]), (300, 1085))
        self.assertEqual(r["system"], "inch")
        self.assertEqual(r["rim_in"], 22.5)

    def test_metric_size_dimensions_computed(self):
        r = sizes.info("315/80R22.5")
        self.assertEqual(r["width_mm"], 315)
        self.assertAlmostEqual(r["diameter_mm"], 1075.5)
        self.assertEqual(r["system"], "metric")

    def test_nearest_stays_on_same_rim_and_excludes_self(self):
        r = sizes.info("315/80R22.5")
        names = [n["size"] for n in r["nearest"]]
        self.assertNotIn("315/80R22.5", names)
        self.assertIn("12R22.5", names)
        for n in names:
            self.assertTrue(n.endswith("22.5"), n)

    def test_nearest_diffs_are_signed(self):
        r = sizes.info("315/80R22.5")
        row = next(n for n in r["nearest"] if n["size"] == "12R22.5")
        self.assertEqual(row["width_diff_mm"], -15)
        self.assertEqual(row["diameter_diff_mm"], 9.5)

    def test_unknown_inch_size_raises(self):
        with self.assertRaises(sizes.SizeError):
            sizes.info("99R22.5")


if __name__ == "__main__":
    unittest.main()
