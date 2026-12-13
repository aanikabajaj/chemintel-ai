"""Start a fresh practice copy for demos and user testing (http://localhost:8502).

It uses invented quotes dated relative to today and never touches data/chemintel.db.
"""

import os
import subprocess
import sys
from dataclasses import replace
from datetime import date, datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src"))

from chemintel import mock, store
from chemintel.checker import load_quotes

SAMPLE_DATE = date(2026, 12, 8)  # the day the sample quote ages were designed around


def build() -> Path:
    folder = ROOT / "data/practice"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{datetime.now():%Y%m%d-%H%M%S-%f}.db"
    db = store.connect(path)
    shift = date.today() - SAMPLE_DATE
    quotes = load_quotes(ROOT / "data/sample/quotes_synthetic.csv")
    store.add_quotes(db, [replace(q, observed_on=q.observed_on + shift) for q in quotes],
                     "practice setup")
    store.add_points(db, mock.trade_points(date.today()) + mock.indicator_points(date.today()))
    store.add_news(db, mock.news(date.today()))
    db.close()
    return path


if __name__ == "__main__":
    environment = {**os.environ, "CHEMINTEL_DB": str(build()),
                   # testers use open mode, with no logins
                   "CHEMINTEL_USERS": str(ROOT / "data/practice/no-users.json"),
                   "CHEMINTEL_MOCK": "1", "CHEMINTEL_COMTRADE_PERMISSION": "0"}
    subprocess.run([sys.executable, "-m", "streamlit", "run", str(ROOT / "app.py"),
                    "--server.port", "8502", "--server.headless", "true"],
                   cwd=ROOT, env=environment)
