import io
import os
import tempfile
import unittest
from datetime import date
from decimal import Decimal
from pathlib import Path
from unittest import mock as patching

from test_checker import FOUR  # also puts src and the project root on the path

from streamlit.testing.v1 import AppTest

import run_mock
from chemintel import agent, alerts, auth, forecast, mock, store
from chemintel.checker import check
from chemintel.ingest import series_csv

ROOT = Path(__file__).resolve().parents[1]
TODAY = date(2026, 12, 13)


class ReadMessageTest(unittest.TestCase):
    def test_reads_a_complete_message(self):
        found = agent.extract(mock.MESSAGE, TODAY)
        f = found.fields
        self.assertEqual((f["chemical_id"], f["price"], f["currency"], f["unit"]),
                         ("caustic_soda", Decimal("42.75"), "INR", "kg"))
        self.assertEqual((f["incoterm"], f["location"], f["form"], f["tax_included"]),
                         ("EXW", "Gujarat", "solid flakes", False))
        self.assertEqual((f["quantity_t"], f["payment_terms"], f["source"]),
                         (Decimal(20), "30 days", "Mock Traders"))
        self.assertEqual(found.missing, [])

    def test_never_guesses_unit_terms_or_tax(self):
        found = agent.extract("Methanol price Rs 31,500. Please confirm.", TODAY)
        self.assertEqual(found.fields["price"], Decimal(31500))
        for name in ("unit", "incoterm", "location"):
            self.assertEqual(found.fields[name], "")
        self.assertIsNone(found.fields["tax_included"])
        self.assertIn("unit", found.missing)

    def test_quantity_is_not_read_as_price(self):
        found = agent.extract("Need 20 MT soda ash light. USD 310 per MT CIF Mundra "
                              "dt 05/12/2026", TODAY)
        self.assertEqual((found.fields["price"], found.fields["currency"],
                          found.fields["quantity_t"], found.fields["observed_on"]),
                         (Decimal(310), "USD", Decimal(20), date(2026, 12, 5)))

    def test_two_prices_are_flagged(self):
        found = agent.extract("acetic acid glacial Rs 52/kg, last week Rs 50/kg", TODAY)
        self.assertTrue(any("more than one price" in n for n in found.notes))


class CheckPriceTest(unittest.TestCase):
    def setUp(self):
        self.group = check(mock.quotes(TODAY), "caustic_soda", TODAY).groups[0]

    def verdict(self, price, unit="t"):
        return agent.check_price(self.group, Decimal(price), unit)

    def test_median_is_ok_and_per_kg_matches(self):
        self.assertEqual(self.verdict("42252").status, "OK")
        self.assertEqual(self.verdict("42.25", "kg").status, "OK")

    def test_far_from_median_needs_review(self):
        self.assertEqual(self.verdict("34000").status, "REVIEW")

    def test_unit_and_digit_errors_are_blocked_with_a_hint(self):
        for wrong, hint in (("42.25", "per kg"), ("4225", "digit"), ("422520", "digit")):
            out = self.verdict(wrong)
            self.assertEqual(out.status, "BLOCK", wrong)
            self.assertIn(hint, " ".join(out.reasons), wrong)

    def test_too_few_quotes_cannot_be_verified(self):
        lone = check(FOUR[:2], FOUR[0].chemical_id, FOUR[0].observed_on).groups[0]
        self.assertEqual(agent.check_price(lone, Decimal(100), "t").status, "BLOCK")


class MockDataTest(unittest.TestCase):
    def test_trending_series_forecast_and_random_walk_is_refused(self):
        points = mock.trade_points(TODAY)
        for code in mock.SERIES:
            series = {p["period"]: float(p["value"]) for p in points
                      if p["series_id"].endswith(code)}
            self.assertEqual(forecast.data_problems(series, TODAY), [])
            passed = [not forecast.accuracy_problems(r)
                      for r in forecast.backtest(forecast.monthly(series))]
            self.assertEqual(all(passed), code != "290511", code)
            self.assertEqual(any(passed), code != "290511", code)

    def test_everything_is_marked_as_mock(self):
        self.assertTrue(all(q.synthetic for q in mock.quotes(TODAY)))
        self.assertTrue(all(p["source_url"] == "mock"
                            for p in mock.trade_points(TODAY) + mock.indicator_points(TODAY)))
        self.assertTrue(all("[MOCK]" in n["title"] for n in mock.news(TODAY)))


class SmallPartsTest(unittest.TestCase):
    def test_series_file_is_validated(self):
        good = ("series_id,period,value,unit,source\n"
                "indicator:methanol:production,2025,280,thousand tonnes,ministry\n")
        self.assertEqual(len(series_csv.parse(io.StringIO(good))), 1)
        for bad in (good.replace("2025", "2025-13"), good.replace("280", "nan"),
                    good.replace("ministry", ""), good.replace("indicator:", "comtrade:")):
            with self.assertRaises(ValueError):
                series_csv.parse(io.StringIO(bad))

    def test_concentration(self):
        self.assertEqual(alerts.concentration([20, 55, 5])[2], "high")
        self.assertEqual(alerts.concentration([20, 15, 10])[2], "low")

    def test_roles(self):
        with tempfile.TemporaryDirectory() as folder:
            users = auth.Users(Path(folder) / "u.json")
            users.add("Entry Person", "a long password", rounds=1000, role="entry")
            users.add("Reviewer", "a long password", rounds=1000)
            self.assertEqual(users.role("Entry Person"), "entry")
            self.assertEqual(users.role("Reviewer"), "reviewer")
            self.assertEqual(users.role("nobody"), "entry")
            with self.assertRaises(ValueError):
                users.add("Other", "a long password", role="boss")


class MockAppTest(unittest.TestCase):
    def test_mock_copy_reads_checks_approves_and_forecasts(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
            env = {"HOME": folder, "USERPROFILE": folder, "CHEMINTEL_MOCK": "1",
                   "CHEMINTEL_DB": str(Path(folder) / "m.db"),
                   "CHEMINTEL_USERS": str(Path(folder) / "users.json")}
            with patching.patch.dict(os.environ, env):
                run_mock.build(Path(folder) / "m.db", date.today())
                app = AppTest.from_file(str(ROOT / "app.py"), default_timeout=90).run()
                self.assertFalse(app.exception)
                self.assertIn("MOCK DATA", app.error[0].value)

                def click(label):
                    next(b for b in app.button if b.label == label).click().run()
                    self.assertFalse(app.exception)

                def field(label):
                    return next(i for i in app.text_input if i.label == label)

                app.sidebar.text_input[0].input("Reviewer").run()
                click("Read with rules")
                field("Quote reference").input("A1")
                click("Save as quote")
                db = store.connect(Path(folder) / "m.db")
                self.assertIn("A1", store.current_quotes(db))
                field("Price you are about to send (INR)").input("4225").run()
                self.assertIn("BLOCK", " ".join(e.value for e in app.error))
                click("Compare quotes")
                click("Approve this price")
                click("Create client summary")
                self.assertIn("SYNTHETIC", app.code[0].value)
                self.assertIn("Forecast of the average import value (MOCK)",
                              [s.value for s in app.subheader])
                db.close()


if __name__ == "__main__":
    unittest.main()
