"""Run the price checker on the synthetic sample quotes."""

import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src"))

from chemintel.checker import check, load_quotes

result = check(load_quotes(ROOT / "data/sample/quotes_synthetic.csv"),
               "caustic_soda", date(2026, 12, 8))

print("SYNTHETIC DEMO DATA")
for group in result.groups:
    print("\nGroup:", ", ".join(f"{k}={v}" for k, v in group.key.items()))
    for item in group.items:
        print(f"  {item.quote.id}: INR {item.per_tonne:,.2f} per tonne  ({item.quote.source})")
    if group.median is not None:
        print(f"  Median {group.median:,.2f}, range {group.low:,.2f} to {group.high:,.2f}")
    for warning in group.warnings:
        print("  Warning:", warning)

print("\nExcluded:")
for q, reason in result.excluded:
    print(f"  {q.id}: {reason}")
