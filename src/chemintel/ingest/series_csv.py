"""Manual import of official or internal series from a CSV file.

Columns: series_id, period (YYYY-MM or YYYY), value, unit, source.
"""

import csv
import math
import re

_SERIES_PATTERNS = (
    re.compile(r"indicator:[a-z_]+:[a-z0-9_]+"),
    re.compile(r"comtrade:[A-Z]{2}:import:\d{6}"),
    re.compile(r"wpi:[A-Z]{2}:[a-z0-9_]+"),
    re.compile(r"price_index:[A-Z]{2}:[a-z0-9_]+"),
)


def parse(handle) -> list[dict]:
    reader = csv.DictReader(handle)
    required = {"series_id", "period", "value", "unit", "source"}
    if not reader.fieldnames or not required <= set(reader.fieldnames):
        raise ValueError("CSV needs columns: series_id, period, value, unit, source")
    points, seen, units, granularities = [], {}, {}, {}
    for line, row in enumerate(reader, 2):
        row = {k: (v or "").strip() for k, v in row.items() if k}
        series_id, period = row.get("series_id", ""), row.get("period", "")
        if not any(p.fullmatch(series_id) for p in _SERIES_PATTERNS):
            raise ValueError(f"line {line}: unsupported series_id; use indicator:chemical:measure, "
                             "comtrade:CC:import:HS6, wpi:CC:item, or price_index:CC:item")
        if not re.fullmatch(r"\d{4}(-(0[1-9]|1[0-2]))?", period):
            raise ValueError(f"line {line}: period must be YYYY-MM or YYYY")
        try:
            value = float(row.get("value", ""))
        except ValueError:
            raise ValueError(f"line {line}: value is not a number") from None
        if not math.isfinite(value) or value < 0:
            raise ValueError(f"line {line}: value must be a finite non-negative number")
        if not row.get("unit") or not row.get("source"):
            raise ValueError(f"line {line}: unit and source are required")
        if len(row["source"]) > 2048 or len(row["unit"]) > 100:
            raise ValueError(f"line {line}: source or unit is too long")
        if series_id in units and units[series_id] != row["unit"]:
            raise ValueError(f"line {line}: unit changed within {series_id}")
        units[series_id] = row["unit"]
        granularity = "monthly" if len(period) == 7 else "annual"
        if series_id in granularities and granularities[series_id] != granularity:
            raise ValueError(f"line {line}: monthly and annual observations cannot be mixed")
        granularities[series_id] = granularity
        key = (series_id, period)
        fingerprint = (row["value"], row["unit"], row["source"])
        if key in seen:
            if seen[key] != fingerprint:
                raise ValueError(f"line {line}: conflicting duplicate for {series_id} {period}")
            continue  # exact repeated row: keep only one observation
        seen[key] = fingerprint
        points.append({"series_id": series_id, "period": period, "value": row["value"],
                       "unit": row["unit"], "estimated": False, "source_url": row["source"]})
    if not points:
        raise ValueError("the file has no rows")
    return sorted(points, key=lambda p: (p["series_id"], p["period"]))
