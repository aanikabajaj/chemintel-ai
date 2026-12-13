"""Start a fresh copy filled with MOCK data (http://localhost:8503).

Every number is invented. It never touches data/chemintel.db.
"""

import os
import subprocess
import sys
from datetime import date, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src"))

from chemintel import mock, store


def build(path: Path, today: date) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    db = store.connect(path)
    store.add_quotes(db, mock.quotes(today), "mock data")
    store.add_points(db, mock.trade_points(today) + mock.indicator_points(today))
    store.add_news(db, mock.news(today))
    db.close()
    return path


if __name__ == "__main__":
    folder = ROOT / "data/mock"
    database = build(folder / f"{datetime.now():%Y%m%d-%H%M%S-%f}.db", date.today())
    environment = {**os.environ, "CHEMINTEL_DB": str(database), "CHEMINTEL_MOCK": "1",
                   "CHEMINTEL_COMTRADE_PERMISSION": "0",
                   "CHEMINTEL_USERS": str(folder / "no-users.json")}
    subprocess.run([sys.executable, "-m", "streamlit", "run", str(ROOT / "app.py"),
                    "--server.port", "8503", "--server.headless", "true",
                    "--server.address", "localhost", "--browser.gatherUsageStats", "false"],
                   cwd=ROOT, env=environment)
