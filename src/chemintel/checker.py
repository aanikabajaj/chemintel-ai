"""Rule-based price checker. Decides which quotes are comparable and why."""

import csv
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal, InvalidOperation
from statistics import median


@dataclass(frozen=True)
class Rules:
    version: str = "0.1-unvalidated"  # thresholds await user interviews
    warn_age_days: int = 15
    max_age_days: int = 30
    min_quotes: int = 3
    outlier_fraction: Decimal = Decimal("0.10")
    approval_days: int = 7
    currency: str = "INR"


# multiplier from "price per unit" to "price per metric tonne"
PER_TONNE = {"t": Decimal(1), "mt": Decimal(1), "kg": Decimal(1000), "quintal": Decimal(10)}

REQUIRED = ("chemical_id", "grade", "form", "country", "location", "observed_on",
            "price", "currency", "unit", "incoterm", "tax_included", "source")


@dataclass(frozen=True)
class Quote:
    id: str
    chemical_id: str = ""
    grade: str = ""
    form: str = ""  # include concentration, e.g. "solution 48%"
    country: str = ""
    location: str = ""
    observed_on: date | None = None
    price: Decimal | None = None
    currency: str = ""
    unit: str = ""
    incoterm: str = ""
    tax_included: bool | None = None
    quantity_t: Decimal | None = None
    payment_terms: str = ""
    source: str = ""
    synthetic: bool = False


@dataclass(frozen=True)
class Normalized:
    quote: Quote
    per_tonne: Decimal
    transformations: tuple[str, ...]
    warnings: tuple[str, ...]


@dataclass
class Group:
    """Quotes that can be compared with each other."""
    key: dict
    items: list[Normalized] = field(default_factory=list)
    median: Decimal | None = None
    low: Decimal | None = None
    high: Decimal | None = None
    warnings: list[str] = field(default_factory=list)


@dataclass
class Result:
    chemical_id: str
    as_of: date
    rules: Rules
    groups: list[Group]
    excluded: list[tuple[Quote, str]]


def _clean(text: str) -> str:
    return " ".join(text.split()).casefold()


def _money(value: Decimal) -> Decimal:
    return value.quantize(Decimal("0.01"))


def _normalize(q: Quote, as_of: date, rules: Rules, fx: dict) -> Normalized | str:
    """Return the normalized quote, or the reason it is excluded."""
    missing = [name for name in REQUIRED if getattr(q, name) in (None, "")]
    if missing:
        return "missing " + ", ".join(missing)
    if not q.price.is_finite() or q.price <= 0:
        return "price must be a positive number"
    age = (as_of - q.observed_on).days
    if age < 0:
        return "dated after the check date"
    if age > rules.max_age_days:
        return f"stale: {age} days old (limit {rules.max_age_days})"
    unit = _clean(q.unit)
    if unit not in PER_TONNE:
        return f"unknown unit '{q.unit}'"

    value = q.price * PER_TONNE[unit]
    steps = []
    if PER_TONNE[unit] != 1:
        steps.append(f"{q.price} per {unit} x {PER_TONNE[unit]} = {value} per t")
    currency = q.currency.strip().upper()
    if currency != rules.currency:
        rate = fx.get((currency, q.observed_on))
        if rate is None:
            return f"no {currency}->{rules.currency} rate for {q.observed_on}"
        steps.append(f"{currency} x {rate} ({q.observed_on}) = {rules.currency}")
        value *= rate

    warnings = []
    if age > rules.warn_age_days:
        warnings.append(f"{age} days old")
    return Normalized(q, _money(value), tuple(steps), tuple(warnings))


def check(quotes, chemical_id: str, as_of: date, rules: Rules = Rules(), fx=None) -> Result:
    """fx maps (currency, date) to the value of one unit in rules.currency."""
    groups: dict[tuple, Group] = {}
    excluded = []
    for q in quotes:
        if q.chemical_id and q.chemical_id != chemical_id:
            excluded.append((q, f"different chemical: {q.chemical_id}"))
            continue
        item = _normalize(q, as_of, rules, fx or {})
        if isinstance(item, str):
            excluded.append((q, item))
            continue
        key = {
            "grade": _clean(q.grade),
            "form": _clean(q.form),
            "country": _clean(q.country),
            "location": _clean(q.location),
            "incoterm": q.incoterm.strip().upper(),
            "tax_included": q.tax_included,
        }
        groups.setdefault(tuple(key.values()), Group(key)).items.append(item)

    for group in groups.values():
        _summarize(group, rules)
    ordered = sorted(groups.values(), key=lambda g: -len(g.items))
    return Result(chemical_id, as_of, rules, ordered, excluded)


def _summarize(group: Group, rules: Rules) -> None:
    values = [i.per_tonne for i in group.items]
    if len({_clean(i.quote.payment_terms) for i in group.items}) > 1:
        group.warnings.append("payment terms differ")
    if len({i.quote.quantity_t for i in group.items}) > 1:
        group.warnings.append("quantities differ")
    if len(values) == 2 and max(values) > min(values) * (1 + rules.outlier_fraction):
        group.warnings.append("the two quotes differ widely: check for a typing or unit error")
    if len(values) < rules.min_quotes:
        group.warnings.append(
            f"only {len(values)} comparable quote(s); {rules.min_quotes} needed for a median")
        return
    group.median = _money(median(values))
    group.low, group.high = min(values), max(values)
    for item in group.items:
        gap = (item.per_tonne - group.median) / group.median
        if abs(gap) > rules.outlier_fraction:
            side = "below" if gap < 0 else "above"
            group.warnings.append(
                f"{item.quote.id} is {abs(gap):.0%} {side} the median: review")


def load_quotes(source) -> list[Quote]:
    """Read quotes from CSV. Unreadable values become missing, so they are excluded."""
    def number(text):
        try:
            return Decimal(text)
        except InvalidOperation:
            return None

    def day(text):
        try:
            return date.fromisoformat(text)
        except ValueError:
            return None

    flags = {"yes": True, "no": False}
    quotes = []
    handle = source if hasattr(source, "read") else open(source, newline="", encoding="utf-8-sig")
    with handle:
        for row in csv.DictReader(handle):
            row = {k: (v or "").strip() for k, v in row.items()}
            row["observed_on"] = day(row.get("observed_on", ""))
            row["price"] = number(row.get("price", ""))
            row["quantity_t"] = number(row.get("quantity_t", ""))
            row["tax_included"] = flags.get(row.get("tax_included", "").lower())
            row["synthetic"] = row.get("synthetic", "").lower() == "yes"
            quotes.append(Quote(**row))
    return quotes
