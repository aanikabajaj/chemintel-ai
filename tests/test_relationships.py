import unittest

from test_profiles import rows


class RelationshipTests(unittest.TestCase):
    def test_links_name_known_chemicals_and_carry_a_read_source(self):
        known = {r["name"] for r in rows("catalogue.csv")}
        for link in rows("relationships.csv"):
            self.assertIn(link["from_chemical"], known)
            self.assertIn(link["to_chemical"], known)
            self.assertTrue(link["source_url"].startswith("https://"))
            self.assertEqual(link["checked"], "page read")


if __name__ == "__main__":
    unittest.main()
