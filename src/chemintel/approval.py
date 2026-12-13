"""Human approval and the client summary generated from the approved record."""

import hashlib
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal

from .checker import Group, Result


class ApprovalError(Exception):
    pass


@dataclass(frozen=True)
class Proposal:
    """What the client would be told. Frozen: a change is a new proposal."""
    chemical_id: str
    grade: str
    form: str
    country: str
    location: str
    incoterm: str
    tax_included: bool
    value: Decimal
    currency: str
    quote_ids: tuple[str, ...]
    oldest_quote: date
    newest_quote: date
    median: Decimal | None
    low: Decimal  # lowest and highest supporting quote
    high: Decimal
    rule_version: str
    valid_until_limit: date  # when the oldest supporting quote turns stale
    synthetic: bool
    statements: tuple[tuple[str, str], ...] = ()  # (text, source)

    def fingerprint(self) -> str:
        return hashlib.sha256(repr(self).encode()).hexdigest()


@dataclass(frozen=True)
class Approval:
    fingerprint: str
    reviewer: str
    approved_on: date
    expires_on: date
    override_reason: str = ""


def propose(result: Result, group: Group, value: Decimal | None = None,
            statements=()) -> Proposal:
    value = group.median if value is None else value
    if value is None or not value.is_finite() or value <= 0:
        raise ApprovalError("a positive value is required; this group may have no median")
    if any(not text.strip() or not source.strip() for text, source in statements):
        raise ApprovalError("every statement needs text and a source")
    dates = [i.quote.observed_on for i in group.items]
    return Proposal(
        chemical_id=result.chemical_id,
        value=value,
        currency=result.rules.currency,
        quote_ids=tuple(i.quote.id for i in group.items),
        oldest_quote=min(dates),
        newest_quote=max(dates),
        median=group.median,
        low=min(i.per_tonne for i in group.items),
        high=max(i.per_tonne for i in group.items),
        rule_version=result.rules.version,
        valid_until_limit=min(dates) + timedelta(days=result.rules.max_age_days),
        synthetic=any(i.quote.synthetic for i in group.items),
        statements=tuple(tuple(s) for s in statements),
        # matching ignores case and spacing; the client sees the words as entered
        **{**group.key, **{name: " ".join(getattr(group.items[0].quote, name).split())
                           for name in ("grade", "form", "country", "location")}},
    )


def approve(proposal: Proposal, reviewer: str, on: date, override_reason: str = "",
            approval_days: int = 7) -> Approval:
    if not reviewer.strip():
        raise ApprovalError("a named reviewer is required")
    if not proposal.low <= proposal.value <= proposal.high:
        raise ApprovalError("value is outside the supporting quotes: check for a typing error")
    if proposal.value != proposal.median and not override_reason.strip():
        raise ApprovalError("value differs from the median: give an override reason")
    if on > proposal.valid_until_limit:
        raise ApprovalError("supporting quotes are stale: run the check again")
    expires = min(on + timedelta(days=approval_days), proposal.valid_until_limit)
    return Approval(proposal.fingerprint(), reviewer, on, expires, override_reason)


def client_summary(proposal: Proposal, approval: Approval | None, on: date) -> str:
    if approval is None:
        raise ApprovalError("not approved")
    if approval.fingerprint != proposal.fingerprint():
        raise ApprovalError("record changed after approval: approve again")
    if not approval.approved_on <= on <= approval.expires_on:
        raise ApprovalError("approval is not valid on this date")
    tax = "tax included" if proposal.tax_included else "tax excluded"
    lines = []
    if proposal.synthetic:
        lines.append("*** SYNTHETIC DEMO DATA - NOT FOR CLIENT USE ***")
    lines += [
        f"Chemical: {proposal.chemical_id.replace('_', ' ').capitalize()}",
        f"Grade / form: {proposal.grade}, {proposal.form}",
        f"Price: {proposal.currency} {proposal.value:,.2f} per tonne, {tax}",
        f"Basis: {proposal.incoterm}, {proposal.location}, {proposal.country}",
        f"Quote dates: {proposal.oldest_quote} to {proposal.newest_quote} "
        f"({len(proposal.quote_ids)} quotes)",
        f"Approved by {approval.reviewer} on {approval.approved_on}; "
        f"valid until {approval.expires_on}",
    ]
    lines += [f"Note: {text} (source: {source})" for text, source in proposal.statements]
    return "\n".join(lines)
