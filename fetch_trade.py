"""Download monthly import data for the pilot chemicals into the database.

This is disabled by default because data-use permission has not been confirmed.
Only pass --permission-confirmed after obtaining written permission for this use.
"""

import argparse
import csv
import os
import sys
import time
import urllib.error
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src"))

from chemintel import store
from chemintel.ingest import comtrade


def months(start: str, end: str):
    year, month = map(int, start.split("-"))
    while f"{year:04d}-{month:02d}" <= end:
        yield f"{year:04d}{month:02d}"
        year, month = (year + 1, 1) if month == 12 else (year, month + 1)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--from", dest="start", required=True, help="YYYY-MM")
    parser.add_argument("--to", dest="end", required=True, help="YYYY-MM")
    parser.add_argument("--permission-confirmed", action="store_true",
                        help="confirm you have written permission for this data use")
    args = parser.parse_args()
    if not args.permission_confirmed:
        parser.error("disabled: obtain and review written permission before downloading or reusing UN Comtrade data")
    with open(ROOT / "data/seed/chemicals.csv", newline="", encoding="utf-8") as handle:
        codes = [c for row in csv.DictReader(handle) for c in row["hs_codes"].split(";")]

    db = store.connect(Path(os.environ.get(
        "CHEMINTEL_DB", str(ROOT / "data/chemintel_public.db"))))
    raw, quota_reached = ROOT / "data/raw/comtrade", False
    for code in codes:
        points, gaps, failed = [], [], []
        for period in months(args.start, args.end):
            saved = sorted(raw.glob(f"{code}_{period}_*.json"))
            if not saved and quota_reached:
                failed.append(f"{period} (not requested: quota reached)")
                continue
            try:
                if saved:  # already downloaded: read the saved reply
                    point = comtrade.parse(saved[-1].read_bytes(), code, period,
                                           comtrade.url(code, period))
                else:
                    time.sleep(5)  # stay within the public rate limit
                    point = comtrade.fetch(code, period, raw)
                points.append(point) if point else gaps.append(period)
            except (urllib.error.URLError, TimeoutError, ValueError) as error:
                failed.append(f"{period} ({error})")
                quota_reached = quota_reached or getattr(error, "code", None) == 403
        added = store.add_points(db, points)
        print(f"HS {code}: {len(points)} months, {added} new or revised, "
              f"{len(gaps)} without data, {len(failed)} failed")
        for line in failed[:3]:
            print("   failed:", line)


if __name__ == "__main__":
    main()
