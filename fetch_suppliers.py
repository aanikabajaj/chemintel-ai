"""India's imports by supplier country for one year, from UN Comtrade.

Disabled by default. Only use after obtaining written permission for this data use.
"""

import argparse
import csv
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src"))

from chemintel.ingest import comtrade

OUTPUT = ROOT / "data/processed/suppliers.csv"


def main(year: str, permission_confirmed: bool = False):
    if not permission_confirmed:
        raise SystemExit("Disabled: obtain and review written permission before downloading or reusing UN Comtrade data.")
    with open(ROOT / "data/seed/chemicals.csv", newline="", encoding="utf-8") as handle:
        codes = [c for row in csv.DictReader(handle) for c in row["hs_codes"].split(";")]
    raw = ROOT / "data/raw/comtrade_partners"
    raw.mkdir(parents=True, exist_ok=True)
    rows = []
    for code in codes:
        query = {"reporterCode": comtrade.INDIA, "period": year, "cmdCode": code,
                 "flowCode": "M", "partner2Code": 0, "motCode": 0, "customsCode": "C00",
                 "includeDesc": "true"}
        address = f"{comtrade.BASE.replace('/C/M/', '/C/A/')}?{urllib.parse.urlencode(query)}"
        saved = raw / f"{code}_{year}.json"
        try:
            if not saved.exists():
                time.sleep(5)
                request = urllib.request.Request(address, headers={"User-Agent": "research-client"})
                with urllib.request.urlopen(request, timeout=60) as response:
                    saved.write_bytes(response.read())
            found = comtrade.suppliers(saved.read_bytes(), code, year, address)
        except (urllib.error.URLError, TimeoutError, ValueError) as error:
            print(f"HS {code}: failed ({error})")
            continue
        rows += found
        print(f"HS {code}: {len(found)} supplier rows")
    if rows:
        OUTPUT.parent.mkdir(parents=True, exist_ok=True)
        with open(OUTPUT, "w", newline="", encoding="utf-8") as handle:
            writer = csv.DictWriter(handle, fieldnames=rows[0])
            writer.writeheader()
            writer.writerows(rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("year", nargs="?", default="2025")
    parser.add_argument("--permission-confirmed", action="store_true",
                        help="confirm you have written permission for this data use")
    args = parser.parse_args()
    main(args.year, args.permission_confirmed)
