import tempfile
import unittest
from dataclasses import replace
from decimal import Decimal
from pathlib import Path

from test_checker import FOUR, TODAY  # also puts src on the path

from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from chemintel import store
from chemintel.approval import ApprovalError


class StoreTests(unittest.TestCase):
    def setUp(self):
        self.conn = store.connect(":memory:")
        self.addCleanup(self.conn.close)
        store.add_quotes(self.conn, FOUR, "tester")
        self.run_id, _ = store.run_check(self.conn, "caustic_soda", TODAY)

    def approve(self):
        return store.approve(self.conn, self.run_id, 0, "Reviewer", TODAY)

    def count(self, table):
        return len(self.conn.rows(getattr(store, f"{table}_table")))

    def test_reimport_creates_no_duplicates(self):
        self.assertEqual(store.add_quotes(self.conn, FOUR, "tester"), 0)
        self.assertEqual(self.count("quote"), 4)

    def test_changed_quote_needs_a_correction(self):
        with self.assertRaises(ValueError):
            store.add_quotes(self.conn, [replace(FOUR[0], price=Decimal("1"))], "tester")

    def test_approved_summary_is_exported_and_logged(self):
        text = store.export_summary(self.conn, self.approve(), TODAY)
        self.assertIn("INR 103.00 per tonne", text)
        self.assertEqual(self.count("export"), 1)

    def test_correction_cancels_the_approval(self):
        decision = self.approve()
        store.correct_quote(self.conn, replace(FOUR[0], price=Decimal("101")),
                            "tester", "supplier revised")
        with self.assertRaises(ApprovalError):
            store.export_summary(self.conn, decision, TODAY)
        with self.assertRaises(ApprovalError):
            self.approve()  # the old check can no longer be approved
        self.assertEqual(self.count("quote"), 5)  # old version is kept

    def test_rejected_check_cannot_be_exported(self):
        decision = store.reject(self.conn, self.run_id, "Reviewer", "doubtful")
        with self.assertRaises(ApprovalError):
            store.export_summary(self.conn, decision, TODAY)
        self.assertEqual(self.count("export"), 1)  # blocked attempt recorded

    def test_records_cannot_be_changed_or_deleted(self):
        for sql in ("UPDATE quote SET data = ''", "DELETE FROM check_run"):
            with self.assertRaises(IntegrityError), self.conn.engine.begin() as c:
                c.execute(text(sql))

    def test_approval_survives_reopening_the_file(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "db.sqlite"
            key = Path(folder) / "audit.key"
            conn = store.connect(path, key)
            store.add_quotes(conn, FOUR, "tester")
            run_id, _ = store.run_check(conn, "caustic_soda", TODAY)
            decision = store.approve(conn, run_id, 0, "Reviewer", TODAY)
            conn.close()
            conn = store.connect(path, key)
            self.assertIn("Reviewer", store.export_summary(conn, decision, TODAY))
            conn.close()


class TamperTests(unittest.TestCase):
    """Someone edits the file directly, removing the triggers first."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.db = store.connect(Path(folder.name) / "db.sqlite", Path(folder.name) / "k.key")
        self.addCleanup(self.db.close)
        store.add_quotes(self.db, FOUR, "tester")
        run_id, _ = store.run_check(self.db, "caustic_soda", TODAY)
        self.decision = store.approve(self.db, run_id, 0, "Reviewer", TODAY)

    def attack(self, *statements):
        with self.db.engine.begin() as c:
            for name in ("quote", "decision", "ledger"):
                for action in ("update", "delete"):
                    c.execute(text(f"DROP TRIGGER IF EXISTS {name}_no_{action}"))
            for sql in statements:
                c.execute(text(sql))
        with self.assertRaises(store.TamperError):
            self.db.verify()
        with self.assertRaises(store.TamperError):
            store.export_summary(self.db, self.decision, TODAY)

    def test_edited_record(self):
        self.attack("UPDATE decision SET reviewer = 'Someone else'")

    def test_deleted_record(self):
        self.attack("DELETE FROM quote WHERE id = 2")

    def test_added_record(self):
        self.attack("INSERT INTO quote (quote_id, data) VALUES ('x', '{}')")

    def test_removed_latest_record_and_its_seal(self):
        self.attack("DELETE FROM decision", "DELETE FROM ledger WHERE table_name = 'decision'")


if __name__ == "__main__":
    unittest.main()
