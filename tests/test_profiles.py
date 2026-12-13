import csv
import unittest
from pathlib import Path

SEED = Path(__file__).resolve().parents[1] / "data/seed"


def rows(name):
    with open(SEED / name, newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


class ProfileDataTests(unittest.TestCase):
    def test_every_fact_has_a_known_chemical_and_a_source(self):
        known = {r["id"] for r in rows("chemicals.csv")}
        for fact in rows("profiles.csv"):
            self.assertIn(fact["chemical_id"], known)
            self.assertIn(fact["field"], {"use", "industry", "producer_country", "buyer_country"})
            self.assertTrue(fact["text"] and fact["source_name"])
            self.assertTrue(fact["source_url"].startswith("https://"))
            self.assertIn(fact["checked"], {"page read", "search summary only"})


if __name__ == "__main__":
    unittest.main()
