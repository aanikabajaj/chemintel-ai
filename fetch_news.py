"""Fetch the last three months of headlines for the pilot chemicals."""

import os
import sys
import time
import urllib.error
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src"))

from chemintel import store
from chemintel.ingest import gdelt


def main():
    db = store.connect(Path(os.environ.get(
        "CHEMINTEL_DB", str(ROOT / "data/chemintel_public.db"))))
    for number, chemical in enumerate(sys.argv[1:] or gdelt.TERMS):
        if number:
            time.sleep(60)  # the public service refuses closely spaced requests
        try:
            items = gdelt.fetch(chemical, ROOT / "data/raw/gdelt")
            print(f"{chemical}: {len(items)} headlines, {store.add_news(db, items)} new")
        except (urllib.error.URLError, TimeoutError, ValueError) as error:
            print(f"{chemical}: failed ({error})")


if __name__ == "__main__":
    main()
