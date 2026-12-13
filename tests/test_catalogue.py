import unittest

from test_profiles import rows


def check_digit_ok(cas: str) -> bool:
    """CAS numbers end in a check digit: weighted sum of the others, mod 10."""
    digits = cas.replace("-", "")
    total = sum(i * int(d) for i, d in enumerate(reversed(digits[:-1]), 1))
    return total % 10 == int(digits[-1])


class CatalogueTests(unittest.TestCase):
    def test_at_least_120_distinct_entries_with_valid_identifiers(self):
        entries = rows("catalogue.csv")
        self.assertGreaterEqual(len(entries), 120)
        for column in ("name", "cas_number"):
            values = [e[column].casefold() for e in entries]
            self.assertEqual(len(values), len(set(values)), column)
        self.assertEqual([e["name"] for e in entries if not check_digit_ok(e["cas_number"])], [])

    def test_pilot_chemicals_match(self):
        listed = {e["cas_number"]: e["name"] for e in rows("catalogue.csv")}
        for pilot in rows("chemicals.csv"):
            self.assertEqual(listed[pilot["cas_number"]], pilot["canonical_name"])


if __name__ == "__main__":
    unittest.main()
