import tempfile
import unittest
from pathlib import Path

import test_checker  # noqa: F401  (puts src on the path)

from chemintel import auth


class AuthTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "users.json"
        self.users = auth.Users(self.path)
        self.users.add("Asha Rao", "correct horse battery", rounds=1000)  # fast for tests

    def test_right_and_wrong_passwords(self):
        self.assertEqual(self.users.check("asha rao", "correct horse battery"), "Asha Rao")
        self.assertIsNone(self.users.check("Asha Rao", "wrong password!"))
        self.assertIsNone(self.users.check("Nobody", "correct horse battery"))

    def test_password_is_not_stored(self):
        self.assertNotIn("correct horse", self.path.read_text())

    def test_repeated_failures_lock_the_name(self):
        for second in range(auth.MAX_FAILURES):
            self.users.check("Asha Rao", "nope nope nope", now=1000 + second)
        with self.assertRaises(PermissionError):
            self.users.check("Asha Rao", "correct horse battery", now=1010)
        self.assertEqual(self.users.check("Asha Rao", "correct horse battery", now=1000 + auth.LOCK_SECONDS + 10),
                         "Asha Rao")

    def test_weak_or_duplicate_accounts_are_refused(self):
        for name, password in (("Bo", "short"), ("asha rao", "another long password")):
            with self.assertRaises(ValueError):
                self.users.add(name, password)


if __name__ == "__main__":
    unittest.main()
