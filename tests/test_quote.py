import unittest

from tradekit.quote import counter, ladder

COSTS = dict(inland_total=350, port_total=420, freight_total=4200, insurance_rate=0.003)


class QuoteTest(unittest.TestCase):
    def test_ladder_is_monotonic(self):
        r = ladder(118, 240, **COSTS)
        self.assertLess(r["EXW"], r["FOB"])
        self.assertLess(r["FOB"], r["CFR"])
        self.assertLess(r["CFR"], r["CIF"])

    def test_fob_spreads_shipment_costs(self):
        self.assertAlmostEqual(ladder(100, 100, inland_total=200, port_total=300)["FOB"], 105.0)

    def test_cif_insurance_formula(self):
        r = ladder(100, 1, freight_total=0, insurance_rate=0.01)
        self.assertAlmostEqual(r["CIF"], round(100 / (1 - 0.011), 2))

    def test_counter_roundtrip(self):
        # accepting our own CIF price should leave exactly the EXW margin
        r = ladder(118, 240, **COSTS)
        c = counter(r["CIF"], "CIF", unit_cost=104, qty=240, **COSTS)
        self.assertAlmostEqual(c["profit_unit"], 14, delta=0.05)

    def test_counter_fob_ignores_freight(self):
        a = counter(120, "FOB", 100, 10, freight_total=999)
        self.assertEqual(a["profit_unit"], 20)

    def test_validation(self):
        with self.assertRaises(ValueError):
            ladder(100, 0)
        with self.assertRaises(ValueError):
            ladder(100, 1, insurance_rate=0.3)
        with self.assertRaises(ValueError):
            counter(100, "DDP", 50, 1)


if __name__ == "__main__":
    unittest.main()
