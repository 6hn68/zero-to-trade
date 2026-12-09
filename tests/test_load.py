import unittest

from tradekit.load import calibration, geometric, plan

HIST = [
    {"size": "315/80R22.5", "container": "40HQ", "actual_pcs": 236},
    {"size": "315/80R22.5", "container": "40HQ", "actual_pcs": 242},
    {"size": "12R22.5", "container": "40HQ", "actual_pcs": 245},
]


class LoadTest(unittest.TestCase):
    def test_geometry_flat_40hq(self):
        # 11 x 2 per layer, 8 layers
        self.assertEqual(geometric("315/80R22.5", "40HQ"), (176, "flat"))

    def test_bigger_box_holds_more(self):
        self.assertGreater(plan("12R22.5", "40HQ")["pcs"], plan("12R22.5", "20GP")["pcs"])

    def test_uncalibrated_without_history(self):
        r = plan("12R22.5", "40hq")
        self.assertFalse(r["calibrated"])
        self.assertEqual(r["pcs"], r["geometric_pcs"])

    def test_calibration_prefers_same_size(self):
        f, n, basis = calibration(HIST, "40HQ", "315/80R22.5")
        self.assertEqual((n, basis), (2, "same size"))
        self.assertAlmostEqual(f, 239 / 176, places=3)

    def test_calibration_falls_back_to_container(self):
        f, n, basis = calibration(HIST, "40HQ", "295/80R22.5")
        self.assertEqual((n, basis), (3, "same container"))

    def test_weight_limit(self):
        r = plan("315/80R22.5", "20GP", unit_kg=500)
        self.assertEqual(r["limited_by"], "weight")
        self.assertLessEqual(r["weight_kg"], r["payload_kg"])

    def test_bad_container(self):
        with self.assertRaises(ValueError):
            plan("12R22.5", "45HC")


if __name__ == "__main__":
    unittest.main()
