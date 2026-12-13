import unittest
from dataclasses import replace

import test_checker  # noqa: F401  (puts src on the path)

from chemintel import scenarios

BASE = scenarios.Buyer(price=100, freight=10, monthly_demand=30, stock=40, safety_stock=10,
                       lead_days=10, order=10, wait_months=1, price_change=0, holding_cost=2)


class ScenarioTests(unittest.TestCase):
    def test_buyer_arithmetic(self):
        out = scenarios.buyer(BASE)
        self.assertEqual((out["days_of_cover"], out["order_within_days"]), (30, 20))
        self.assertAlmostEqual(out["buy_now"], 1122)
        self.assertAlmostEqual(out["buy_later"], 1100)
        self.assertTrue(out["runs_short"])

    def test_breakeven_makes_both_choices_equal(self):
        change = scenarios.buyer(BASE)["breakeven_change"]
        out = scenarios.buyer(replace(BASE, price_change=change))
        self.assertAlmostEqual(out["saving_by_waiting"], 0)

    def test_seller_margin_is_share_of_price(self):
        out = scenarios.seller(70, 1000, 100, 20)
        self.assertEqual((out["unit_cost"], out["price"]), (80, 100))
        self.assertAlmostEqual(out["monthly_profit"], 2000)

    def test_impossible_inputs_are_refused(self):
        for call in (lambda: scenarios.buyer(replace(BASE, monthly_demand=0)),
                     lambda: scenarios.seller(70, 0, 0, 10),
                     lambda: scenarios.seller(70, 0, 10, 100)):
            with self.assertRaises(ValueError):
                call()

    def test_landed_cost(self):
        self.assertAlmostEqual(scenarios.landed(100, 20, 10), 132)


if __name__ == "__main__":
    unittest.main()
