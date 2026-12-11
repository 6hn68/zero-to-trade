import unittest

from tradekit import hs


class TestHs(unittest.TestCase):
    def test_truck_tyre(self):
        r = hs.suggest("new truck tyre 315/80R22.5")
        self.assertEqual(r[0]["code"], "401120")
        self.assertEqual(r[0]["confidence"], "high")

    def test_car_tyre(self):
        r = hs.suggest("passenger car tyre 205/55R16")
        self.assertEqual(r[0]["code"], "401110")

    def test_agricultural(self):
        r = hs.suggest("tractor tyre, agricultural use")
        self.assertEqual(r[0]["code"], "401170")

    def test_retreaded_truck(self):
        r = hs.suggest("retreaded truck tyre")
        self.assertEqual(r[0]["code"], "401212")

    def test_used(self):
        r = hs.suggest("used tyres, mixed sizes")
        self.assertEqual(r[0]["code"], "401220")

    def test_inner_tube(self):
        r = hs.suggest("inner tube for truck tyre")
        self.assertEqual(r[0]["code"], "401390")

    def test_inner_tube_car(self):
        r = hs.suggest("car inner tube")
        self.assertEqual(r[0]["code"], "401310")

    def test_aircraft(self):
        r = hs.suggest("aircraft tyre")
        self.assertEqual(r[0]["code"], "401130")

    def test_motorcycle(self):
        r = hs.suggest("motorcycle tyre")
        self.assertEqual(r[0]["code"], "401140")

    def test_no_tyre_word(self):
        self.assertEqual(hs.suggest("steel wheel rim"), [])

    def test_empty(self):
        self.assertEqual(hs.suggest(""), [])

    def test_ambiguous_is_check_not_high(self):
        r = hs.suggest("tyre")
        self.assertEqual(r, [])

    def test_list_all_covers_headings(self):
        codes = [c for c, _ in hs.list_all()]
        self.assertIn("401110", codes)
        self.assertIn("401220", codes)
        self.assertIn("401390", codes)
        self.assertEqual(len(codes), len(set(codes)))


if __name__ == "__main__":
    unittest.main()
