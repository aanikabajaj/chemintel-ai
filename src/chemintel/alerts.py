"""Coverage labels and alerts, each with its evidence and the rule that raised it."""

from dataclasses import dataclass
from datetime import date

from .checker import Rules, check
from .forecast import MAX_AGE_MONTHS, MIN_POINTS, month_index

MOVE = 0.20          # month-on-month change in import value that raises an alert
NEWS_DAYS = 30
PARTIAL_MONTHS = 12


@dataclass(frozen=True)
class Alert:
    chemical_id: str
    kind: str
    evidence: str
    date: str
    rule: str
    confidence: str


def _age_in_months(period: str, today: date) -> int:
    return today.year * 12 + today.month - 1 - month_index(period)


def coverage(chemical_id, quotes, series, today, rules=Rules(), count_test=False):
    """('Full' | 'Partial' | 'Insufficient', what is missing).

    quotes: list of Quote; series: {name: {period: value}}. Test data counts only in the labelled mock copy.
    """
    real = [q for q in quotes if count_test or not q.synthetic]
    comparable = any(g.median is not None
                     for g in check(real, chemical_id, today, rules).groups)
    long_series = any(len(s) >= MIN_POINTS and _age_in_months(max(s), today) <= MAX_AGE_MONTHS
                      for s in series.values() if s)
    missing = []
    if not comparable:
        missing.append(f"fewer than {rules.min_quotes} current comparable quotes")
    if not long_series:
        missing.append(f"no current import series of {MIN_POINTS}+ months")
    if not missing:
        return "Full", missing
    some = comparable or any(len(s) >= PARTIAL_MONTHS for s in series.values())
    return ("Partial" if some else "Insufficient"), missing


def quote_alerts(chemical_id, quotes, today, rules=Rules()):
    result = check(quotes, chemical_id, today, rules)
    alerts = []
    test = {q.id for q in quotes if q.synthetic}

    def add(kind, ids, evidence, day, rule):
        note = "test data" if test & set(ids) else "from entered quotes"
        alerts.append(Alert(chemical_id, kind, evidence, str(day), rule, note))

    for q, reason in result.excluded:
        if q.chemical_id == chemical_id and reason.startswith("stale"):
            add("Stale quote", [q.id], f"{q.id} from {q.source}: {reason}", q.observed_on,
                f"older than {rules.max_age_days} days")
    for group in result.groups:
        if group.median is None:
            continue
        for item in group.items:
            gap = (item.per_tonne - group.median) / group.median
            if abs(gap) > rules.outlier_fraction:
                add("Source difference", [item.quote.id],
                    f"{item.quote.id} from {item.quote.source}: {gap:+.0%} against the "
                    f"{group.key['incoterm']} {group.key['location']} median",
                    item.quote.observed_on, f"more than {rules.outlier_fraction:.0%} from median")
    return alerts


def series_alerts(chemical_id, name, points, today):
    """Only the latest month is judged, and only against the month just before it."""
    if not points:
        return []
    latest = max(points)
    alerts = []
    age = _age_in_months(latest, today)
    if age > MAX_AGE_MONTHS:
        alerts.append(Alert(chemical_id, "Old import data", f"{name}: latest month is {latest}",
                            latest, f"more than {MAX_AGE_MONTHS} months old", "certain"))
    previous = [p for p in points if month_index(p) == month_index(latest) - 1]
    if previous:
        change = points[latest] / points[previous[0]] - 1
        if abs(change) > MOVE:
            alerts.append(Alert(
                chemical_id, "Unusual movement",
                f"{name}: import value {change:+.0%} from {previous[0]} to {latest}",
                latest, f"month-on-month change over {MOVE:.0%}",
                "low: averages can move with shipment mix"))
    return alerts


def news_alerts(chemical_id, items, today):
    watched = {"supply disruption", "trade policy", "geopolitics"}
    alerts = []
    for item in items:
        age = (today - date.fromisoformat(item["first_seen"])).days
        events = watched & set(item["events"])
        if chemical_id in item["chemicals"] and events and 0 <= age <= NEWS_DAYS:
            alerts.append(Alert(
                chemical_id, "News event", f"{item['title']} ({item['url']})",
                item["first_seen"], f"{', '.join(sorted(events))} headline within {NEWS_DAYS} days",
                "unverified headline"))
    return alerts


def concentration(shares: list[float]):
    """(top share, top three share, level) from suppliers' percentage shares."""
    ordered = sorted(shares, reverse=True)
    top, three = ordered[0], sum(ordered[:3])
    level = "high" if top >= 50 or three >= 75 else "moderate" if top >= 30 else "low"
    return top, three, level
