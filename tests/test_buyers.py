import json
import os
import unittest

from tradekit.buyers import excluded, rank, rule_score

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BUYERS = json.load(open(os.path.join(ROOT, "data/buyers.example.json")))
SELLER = json.load(open(os.path.join(ROOT, "data/profile.example.json")))


class BuyersTest(unittest.TestCase):
    def test_cert_gate(self):
        s, why = rule_score({"categories": ["TBR"], "certs": []},
                            {"categories": ["TBR"], "certs_required": ["SONCAP"], "country": "Nigeria"})
        self.assertIsNone(s)
        self.assertEqual(why, ["needs SONCAP"])

    def test_category_gate(self):
        names = [n for n, _ in excluded(SELLER, BUYERS)]
        self.assertIn("Lakeside Motors", names)  # PCR only

    def test_top_result_explained(self):
        top = rank(SELLER, BUYERS, top=1)[0]
        self.assertIn(top["name"], {"Kilima Truck Parts", "Djibouti Transit Supply"})
        self.assertTrue(any("target market" in r for r in top["reasons"]))

    def test_private_contacts_dropped(self):
        top = rank(SELLER, BUYERS[:1])[0]  # Kilima has one personal address on file
        self.assertTrue(all(c.get("source") for c in top["contacts"]))
        self.assertFalse(any("private" in c["value"] for c in top["contacts"]))

    def test_github_sourced_contact_dropped(self):
        b = dict(BUYERS[0], contacts=[{"type": "email", "value": "a@b.example", "source": "GitHub profile"}])
        self.assertEqual(rank(SELLER, [b])[0]["contacts"], [])

    def test_modes(self):
        for mode in ("rules", "bm25", "hybrid"):
            self.assertTrue(rank(SELLER, BUYERS, mode=mode, top=3))
        with self.assertRaises(ValueError):
            rank(SELLER, BUYERS, mode="magic")


if __name__ == "__main__":
    unittest.main()
