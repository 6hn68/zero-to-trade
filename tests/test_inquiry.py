import unittest

from tradekit.inquiry import check, extract, reply_draft


class InquiryTest(unittest.TestCase):
    def test_complete_inquiry(self):
        r = check("Quote 2x40HQ 315/80R22.5 CIF Mombasa, 30% deposit T/T, ship within 30 days")
        self.assertEqual(r["score"], 100)
        self.assertEqual(r["missing"], [])
        self.assertEqual(r["fields"]["quantity"], ["2x40HQ"])

    def test_vague_inquiry_gets_questions(self):
        r = check("pls best price truck tyres")
        self.assertEqual(r["score"], 0)
        self.assertEqual(len(r["follow_up"]), 6)
        self.assertIn("destination port", reply_draft("pls best price"))

    def test_rim_size_is_not_quantity(self):
        self.assertNotIn("quantity", extract("price for 22.5 tires"))

    def test_aliases(self):
        f = extract("CNF Tema, LC at sight, 1x20GP")
        self.assertEqual(f["incoterm"], "CFR")
        self.assertEqual(f["payment"], "L/C")
        self.assertEqual(f["quantity"], ["1x20GP"])

    def test_hc_means_hq(self):
        self.assertEqual(extract("3 x 40 HC to Jebel Ali")["quantity"], ["3x40HQ"])

    def test_complete_has_no_draft(self):
        self.assertIsNone(reply_draft("2x40HQ 12R22.5 FOB Lagos TT shipment within 10 days"))


if __name__ == "__main__":
    unittest.main()
