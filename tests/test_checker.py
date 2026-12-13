import sys
import unittest
from dataclasses import replace
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from chemintel.approval import ApprovalError, approve, client_summary, propose
from chemintel.checker import Quote, check

TODAY = date(2026, 12, 8)


def quote(id, price, **changes):
    base = Quote(id=id, chemical_id="caustic_soda", grade="industrial", form="solid",
                 country="India", location="Gujarat", observed_on=TODAY,
                 price=Decimal(price), currency="INR", unit="t", incoterm="EXW",
                 tax_included=False, source="test")
    return replace(base, **changes)


def run(*quotes, **kwargs):
    return check(quotes, "caustic_soda", TODAY, **kwargs)


FOUR = (quote("a", "100"), quote("b", "102"), quote("c", "104"), quote("d", "106"))


class CheckerTests(unittest.TestCase):
    def test_matching_quotes_give_median_and_range(self):
        group = run(*FOUR).groups[0]
        self.assertEqual((group.median, group.low, group.high), (103, 100, 106))

    def test_incoterms_are_not_mixed(self):
        result = run(quote("a", "100"), quote("b", "120", incoterm="CIF"))
        self.assertEqual(len(result.groups), 2)

    def test_forms_are_not_compared(self):
        result = run(quote("a", "100"), quote("b", "50", form="solution 48%"))
        self.assertEqual(len(result.groups), 2)

    def test_kg_and_tonne_normalize(self):
        group = run(quote("a", "42000"), quote("b", "42", unit="kg")).groups[0]
        self.assertEqual([i.per_tonne for i in group.items], [42000, 42000])

    def test_foreign_currency_needs_a_dated_rate(self):
        usd = quote("a", "500", currency="USD")
        self.assertIn("rate", run(usd).excluded[0][1])
        result = run(usd, fx={("USD", TODAY): Decimal("80")})
        self.assertEqual(result.groups[0].items[0].per_tonne, 40000)

    def test_missing_currency_is_excluded(self):
        self.assertIn("currency", run(quote("a", "100", currency="")).excluded[0][1])

    def test_stale_quote_is_excluded(self):
        old = quote("a", "100", observed_on=TODAY - timedelta(days=31))
        self.assertIn("stale", run(old).excluded[0][1])

    def test_low_quote_is_flagged_and_kept(self):
        group = run(*FOUR, quote("low", "70")).groups[0]
        self.assertEqual(len(group.items), 5)
        self.assertTrue(any(w.startswith("low ") for w in group.warnings))

    def test_two_quotes_give_no_median(self):
        self.assertIsNone(run(*FOUR[:2]).groups[0].median)


class ApprovalTests(unittest.TestCase):
    def setUp(self):
        result = run(*FOUR)
        self.proposal = propose(result, result.groups[0])
        self.approval = approve(self.proposal, "Reviewer", TODAY)

    def test_summary_matches_approved_record(self):
        text = client_summary(self.proposal, self.approval, TODAY)
        for part in ("Chemical: Caustic soda", "Gujarat, India", "INR 103.00 per tonne", "tax excluded", "EXW", "industrial, solid"):
            self.assertIn(part, text)

    def test_export_without_approval_is_blocked(self):
        with self.assertRaises(ApprovalError):
            client_summary(self.proposal, None, TODAY)

    def test_expired_approval_is_blocked(self):
        with self.assertRaises(ApprovalError):
            client_summary(self.proposal, self.approval, TODAY + timedelta(days=8))

    def test_change_after_approval_is_blocked(self):
        changed = replace(self.proposal, value=Decimal("90"))
        with self.assertRaises(ApprovalError):
            client_summary(changed, self.approval, TODAY)

    def test_override_needs_a_reason(self):
        changed = replace(self.proposal, value=Decimal("90"))
        with self.assertRaises(ApprovalError):
            approve(changed, "Reviewer", TODAY)

    def test_mistyped_value_is_blocked_even_with_a_reason(self):
        typo = replace(self.proposal, value=Decimal("10.3"))
        with self.assertRaises(ApprovalError):
            approve(typo, "Reviewer", TODAY, override_reason="agreed")

    def test_two_far_apart_quotes_are_flagged(self):
        group = run(quote("a", "42000"), quote("b", "42")).groups[0]
        self.assertTrue(any("typing" in w for w in group.warnings))

    def test_approval_never_outlives_the_quotes(self):
        day = TODAY - timedelta(days=28)
        result = run(*(replace(q, observed_on=day) for q in FOUR))
        approval = approve(propose(result, result.groups[0]), "Reviewer", TODAY)
        self.assertEqual(approval.expires_on, day + timedelta(days=30))


if __name__ == "__main__":
    unittest.main()
