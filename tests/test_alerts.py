import unittest
from dataclasses import replace
from datetime import timedelta
from decimal import Decimal

from test_checker import FOUR, TODAY, quote  # also puts src on the path

from chemintel import alerts
from chemintel.forecast import month_index, month_name


def months(count, last="2026-10", value=100.0):
    end = month_index(last)
    return {month_name(end - i): value for i in range(count)}


class CoverageTests(unittest.TestCase):
    def state(self, quotes, series):
        return alerts.coverage("caustic_soda", quotes, series, TODAY)[0]

    def test_three_states(self):
        self.assertEqual(self.state(FOUR, {"a": months(60)}), "Full")
        self.assertEqual(self.state([], {"a": months(60)}), "Partial")
        self.assertEqual(self.state([], {"a": months(5)}), "Insufficient")

    def test_invented_quotes_do_not_count(self):
        fake = [replace(q, synthetic=True) for q in FOUR]
        self.assertEqual(self.state(fake, {}), "Insufficient")


class AlertTests(unittest.TestCase):
    def test_stale_and_different_quotes(self):
        old = quote("old", "100", observed_on=TODAY - timedelta(days=40))
        raised = alerts.quote_alerts("caustic_soda", [*FOUR, quote("low", "70"), old], TODAY)
        self.assertEqual([a.kind for a in raised], ["Stale quote", "Source difference"])

    def test_movement_needs_the_month_just_before(self):
        points = {**months(1, "2026-10", 150.0), **months(1, "2026-09")}
        self.assertEqual(alerts.series_alerts("x", "n", points, TODAY)[0].kind, "Unusual movement")
        gap = {**months(1, "2026-10", 150.0), **months(1, "2026-08")}
        self.assertEqual(alerts.series_alerts("x", "n", gap, TODAY), [])

    def test_only_recent_watched_news(self):
        item = {"title": "t", "url": "u", "chemicals": ["methanol"],
                "events": ["supply disruption"], "first_seen": "2026-12-01"}
        old = {**item, "first_seen": "2026-09-01"}
        market = {**item, "events": ["price or market"]}
        self.assertEqual(len(alerts.news_alerts("methanol", [item, old, market], TODAY)), 1)


if __name__ == "__main__":
    unittest.main()
