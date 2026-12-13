"""Import-time data quality checks. Observations are flagged, never silently rewritten."""

from collections import defaultdict
from statistics import median

from .forecast import month_index, month_name


def inspect_series(points: list[dict]) -> list[dict]:
    """Summarize coverage, provenance, gaps and possible monthly outliers per series."""
    groups = defaultdict(list)
    for point in points:
        groups[point["series_id"]].append(point)
    reports = []
    for series_id, rows in sorted(groups.items()):
        rows.sort(key=lambda row: row["period"])
        periods = [row["period"] for row in rows]
        monthly = all(len(period) == 7 for period in periods)
        gaps = []
        if monthly and periods:
            first, last = month_index(periods[0]), month_index(periods[-1])
            present = set(periods)
            gaps = [month_name(i) for i in range(first, last + 1)
                    if month_name(i) not in present]
        outliers = []
        values = []
        for row in rows:
            value = float(row["value"])
            typical = median(values[-12:]) if len(values) >= 6 else None
            if typical and (value > typical * 3 or value < typical / 3):
                outliers.append(row["period"])
            values.append(value)
        reports.append({
            "series_id": series_id,
            "observations": len(rows),
            "period": f"{periods[0]} to {periods[-1]}",
            "frequency": "monthly" if monthly else "annual",
            "unit": rows[0]["unit"],
            "sources": len({row["source_url"] for row in rows}),
            "missing_periods": gaps,
            "possible_outliers": outliers,
        })
    return reports
