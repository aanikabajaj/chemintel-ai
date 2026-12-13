import json
import unittest

import test_checker  # noqa: F401  (puts src on the path)

from chemintel import store
from chemintel.ingest import comtrade


def body(value=71067510.493, weight=238159474.0):
    # field values from a real preview reply for methanol, January 2024
    row = {"cmdCode": "290511", "period": "202401", "partner2Code": 0, "motCode": 0,
           "customsCode": "C00", "primaryValue": value, "netWgt": weight,
           "isNetWgtEstimated": False}
    return json.dumps({"data": [row], "error": ""}).encode()


def parse(data):
    return comtrade.parse(data, "290511", "202401", "test")


class ComtradeTests(unittest.TestCase):
    def test_unit_value_per_tonne(self):
        point = parse(body())
        self.assertEqual((point["period"], point["value"]), ("2024-01", "298.40"))
        self.assertEqual(point["series_type"], "trade_unit_value")

    def test_missing_weight_or_data_is_a_gap_not_a_number(self):
        self.assertIsNone(parse(body(weight=0)))
        self.assertIsNone(parse(b'{"data": [], "error": ""}'))

    def test_weight_given_only_as_quantity_in_kg(self):
        reply = json.loads(body(weight=0))
        reply["data"][0].update(altQty=238159474.0, altQtyUnitCode=8)
        self.assertEqual(parse(json.dumps(reply).encode())["value"], "298.40")
        reply["data"][0]["altQtyUnitCode"] = -1  # unknown unit: do not guess
        self.assertIsNone(parse(json.dumps(reply).encode()))

    def test_suppliers_ranked_with_share_of_world_total(self):
        rows = [{"cmdCode": "290511", "partnerCode": c, "partnerDesc": n, "primaryValue": v}
                for c, n, v in ((0, "World", 200), (1, "A", 50), (2, "B", 100))]
        reply = json.dumps({"data": rows}).encode()
        out = comtrade.suppliers(reply, "290511", "2025", "test")
        self.assertEqual([(r["country"], r["share_percent"]) for r in out],
                         [("B", 50.0), ("A", 25.0)])

    def test_revisions_are_added_and_repeats_skipped(self):
        db = store.connect(":memory:")
        self.addCleanup(db.close)
        self.assertEqual(store.add_points(db, [parse(body())]), 1)
        self.assertEqual(store.add_points(db, [parse(body())]), 0)
        self.assertEqual(store.add_points(db, [parse(body(value=80000000))]), 1)
        self.assertEqual(len(db.rows(store.point_table)), 2)
        latest = store.series(db, "comtrade:IN:import:290511")
        self.assertEqual(latest["2024-01"]["value"], "335.91")
        db.verify()


if __name__ == "__main__":
    unittest.main()
