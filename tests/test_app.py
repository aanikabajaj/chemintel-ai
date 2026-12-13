import os
import tempfile
import unittest
from dataclasses import replace
from datetime import date
from pathlib import Path
from unittest import mock

from test_checker import FOUR  # also puts src on the path

from streamlit.testing.v1 import AppTest

from chemintel import store

APP = str(Path(__file__).resolve().parents[1] / "app.py")


class AppFlowTest(unittest.TestCase):
    def test_compare_approve_and_create_summary(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
            path = str(Path(folder) / "app.db")
            env = {"CHEMINTEL_DB": path, "HOME": folder, "USERPROFILE": folder,
                   "CHEMINTEL_USERS": str(Path(folder) / "users.json")}
            with mock.patch.dict(os.environ, env):
                db = store.connect(path)
                store.add_quotes(db, [replace(q, observed_on=date.today()) for q in FOUR], "t")

                def click(label):
                    next(b for b in app.button if b.label == label).click().run()
                    self.assertFalse(app.exception)

                app = AppTest.from_file(APP, default_timeout=30).run()
                app.sidebar.text_input[0].input("Reviewer").run()
                click("Compare quotes")
                click("Approve this price")
                click("Create client summary")
                self.assertIn("INR 103.00 per tonne", app.code[0].value)
                self.assertIn("nothing has been downloaded",
                              " ".join(w.value for w in app.warning))
                store.add_points(db, [
                    {"series_id": "comtrade:IN:import:281511", "period": f"2024-{m:02d}",
                     "value": "500", "unit": "u", "estimated": False, "source_url": "test"}
                    for m in range(1, 13)])
                app.run()
                self.assertFalse(app.exception)
                self.assertIn("No forecast", [s.value for s in app.subheader])
                def field(label):
                    return next(i for i in app.text_input if i.label == label)

                field("Headline, as published").input("Methanol plant fire in China")
                field("Link to the original").input("https://example.com/story")
                next(d for d in app.date_input if d.label == "Publication date").set_value(date.today())
                click("Save headline")
                self.assertEqual(store.news(db)[0]["entered_by"], "Reviewer")
                db.close()


class LoginTest(unittest.TestCase):
    def test_login_required_when_accounts_exist(self):
        from chemintel import auth
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
            users = Path(folder) / "users.json"
            auth.Users(users).add("Asha Rao", "correct horse battery", rounds=1000)
            env = {"CHEMINTEL_DB": str(Path(folder) / "a.db"), "HOME": folder,
                   "USERPROFILE": folder, "CHEMINTEL_USERS": str(users)}
            with mock.patch.dict(os.environ, env):
                app = AppTest.from_file(APP, default_timeout=30).run()
                self.assertEqual(len(app.sidebar.text_input), 2)  # name and password
                app.sidebar.text_input[0].input("Asha Rao")
                app.sidebar.text_input[1].input("wrong password!")
                next(b for b in app.sidebar.button if b.label == "Sign in").click().run()
                self.assertIn("wrong", app.sidebar.error[0].value)
                app.sidebar.text_input[1].input("correct horse battery")
                next(b for b in app.sidebar.button if b.label == "Sign in").click().run()
                self.assertIn("Asha Rao", " ".join(m.value for m in app.sidebar.markdown))


if __name__ == "__main__":
    unittest.main()
