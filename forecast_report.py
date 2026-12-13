"""Backtest every stored trade series and write docs/forecast_report.md."""

import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "src"))

from chemintel import forecast, store

SERIES = {"281511": "Caustic soda, solid", "283620": "Soda ash",
          "291521": "Acetic acid", "290511": "Methanol"}


def main():
    db = store.connect(ROOT / "data/chemintel.db")
    db.verify()
    today = date.today()
    lines = ["# Forecast backtest report", "",
             f"Generated {today}. Series: India CIF import unit value, USD per tonne "
             "(not a price quote).", "",
             f"Method: rolling origin from month {forecast.FIRST_WINDOW}; the model is chosen "
             f"before the last {forecast.HOLDOUT} months and scored on them, against the better of the two naive forecasts. Months more than 3x "
             "from the previous 12-month median are replaced for modelling and not scored."]
    for code, name in SERIES.items():
        stored = store.series(db, f"comtrade:IN:import:{code}")
        lines += ["", f"## {name} (HS {code})", ""]
        if not stored:
            lines.append("**No forecast:** no data.")
            continue
        points = {k: float(v["value"]) for k, v in stored.items()}
        problems = forecast.data_problems(points, today)
        values = forecast.monthly(points)
        lines.append(f"{len(points)} months, {min(points)} to {max(points)}.")
        if len(values) < forecast.MIN_POINTS:
            lines += ["", "**No forecast:** " + "; ".join(problems) + "."]
            continue
        skipped = [forecast.month_name(forecast.month_index(min(points)) + i)
                   for i in sorted(forecast.clean(values)[1])]
        lines += [f"Months not scored: {', '.join(skipped) or 'none'}.", "",
                  "| Months ahead | Model | Error | Naive error | Improvement | Range held "
                  "| Tests | Accuracy rules |", "|---|---|---|---|---|---|---|---|"]
        for r in forecast.backtest(values):
            failed = forecast.accuracy_problems(r)
            lines.append(f"| {r.h} | {r.model} | {r.mae:.1f} | {r.baseline_mae:.1f} ({r.baseline}) "
                         f"| {r.skill:+.0%} | {r.coverage:.0%} | {r.tested} | "
                         f"{'; '.join(failed) or 'pass'} |")
        if problems:
            lines += ["", "**No forecast shown:** " + "; ".join(problems) + "."]
    text = "\n".join(lines) + "\n"
    (ROOT / "docs/forecast_report.md").write_text(text, encoding="utf-8")
    print(text)


if __name__ == "__main__":
    main()
