import unittest

from tradekit.sizes import SizeError, dimensions, find_sizes, normalize


class SizesTest(unittest.TestCase):
    def test_normalize(self):
        self.assertEqual(normalize("315/80 r22.5"), "315/80R22.5")
        self.assertEqual(normalize("12 R 22.5"), "12R22.5")
        self.assertEqual(normalize("17.5R25"), "17.5R25")

    def test_metric_diameter(self):
        w, od = dimensions("315/80R22.5")
        self.assertEqual(w, 315)
        self.assertAlmostEqual(od, 22.5 * 25.4 + 2 * 315 * 0.8, places=1)

    def test_inch_table(self):
        self.assertEqual(dimensions("12R22.5"), (300, 1085))

    def test_unknown(self):
        with self.assertRaises(SizeError):
            dimensions("14R19.5")
        with self.assertRaises(SizeError):
            normalize("hello")

    def test_find_in_text(self):
        t = "need 315/80R22.5, 12r22.5 and again 315/80 R22.5, also 22.5 tires"
        self.assertEqual(find_sizes(t), ["315/80R22.5", "12R22.5"])


if __name__ == "__main__":
    unittest.main()
