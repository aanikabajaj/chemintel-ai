"""MOCK data for demonstrations. Every number here is invented and repeatable.

Nothing in this module describes a real market, supplier or event.
"""

import math
import random
from dataclasses import replace
from datetime import date, timedelta
from decimal import Decimal

from .checker import Quote
from .forecast import month_index, month_name
from .ingest import gdelt

SOURCE = "mock"
MONTHS = 60

# chemical, grade, form, location, incoterm, currency, typical price per tonne, price factors
QUOTE_SETS = (
    ("caustic_soda", "industrial", "solid flakes", "Gujarat", "EXW", "INR", 42000,
     (1.0, 1.012, 1.024, 0.79)),
    ("caustic_soda", "industrial", "solid flakes", "Mundra", "CIF", "INR", 45500, (0.99, 1.0, 1.015)),
    ("soda_ash", "industrial", "light", "Gujarat", "EXW", "INR", 31000, (0.98, 1.0, 1.02, 1.035)),
    ("acetic_acid", "industrial", "glacial 99.8%", "Mumbai", "EXW", "INR", 52000,
     (0.985, 1.0, 1.02)),
    ("methanol", "industrial", "liquid 99.85%", "Kandla", "EXW", "INR", 31500, (0.99, 1.0, 1.01)),
    ("methanol", "industrial", "liquid 99.85%", "Kandla", "CIF", "USD", 392, (0.99, 1.0, 1.012)),
)
# HS code: base USD per tonne, monthly trend, seasonal swing, noise, random-walk step
SERIES = {
    "281511": (520, 0.006, 0.09, 0.012, 0.0),
    "281512": (430, 0.005, 0.08, 0.012, 0.0),
    "283620": (290, 0.004, 0.07, 0.010, 0.0),
    "291521": (610, 0.003, 0.10, 0.014, 0.0),
    "290511": (340, 0.0, 0.0, 0.0, 0.07),  # a pure random walk: should get no forecast
}
USD_INR = Decimal("84.50")


def quotes(today: date) -> list[Quote]:
    out = []
    for number, (chemical, grade, form, location, incoterm, currency, price, factors) in \
            enumerate(QUOTE_SETS, 1):
        for i, factor in enumerate(factors):
            out.append(Quote(
                id=f"M{number}{chr(65 + i)}", chemical_id=chemical, grade=grade, form=form,
                country="India", location=location,
                observed_on=today - timedelta(days=2 + 2 * i),
                price=Decimal(round(price * factor)), currency=currency, unit="t",
                incoterm=incoterm, tax_included=False, quantity_t=Decimal(20),
                payment_terms="30 days", source=f"Mock supplier {chr(65 + i)}{number}",
                synthetic=True))
    first = out[0]
    out += [  # deliberate problems, so the exclusions can be shown
        replace(first, id="M9A", observed_on=today - timedelta(days=45),
                source="Mock supplier with an old quote"),
        replace(first, id="M9B", currency="", source="Mock supplier with no currency"),
    ]
    return out


def fx(today: date) -> dict:
    """USD rates for every recent quote date."""
    return {("USD", today - timedelta(days=d)): USD_INR for d in range(31)}


def _months(today: date) -> list[str]:
    last = today.year * 12 + today.month - 1 - 2  # trade data arrives late
    return [month_name(i) for i in range(last - MONTHS + 1, last + 1)]


def _point(series_id, period, value, unit):
    return {"series_id": series_id, "period": period, "value": f"{value:.2f}", "unit": unit,
            "estimated": False, "source_url": SOURCE}


def trade_points(today: date) -> list[dict]:
    points = []
    for code, (base, trend, swing, noise, walk) in SERIES.items():
        # fixed seeds: chosen so the four trending series can show a forecast
        rng = random.Random(int(code) if walk else 1)
        level = base
        for i, period in enumerate(_months(today)):
            season = 1 + swing * math.sin(2 * math.pi * (month_index(period) % 12) / 12)
            level *= math.exp(rng.gauss(0, walk)) if walk else 1
            value = level * (1 + trend * i) * season * (1 + rng.gauss(0, noise))
            points.append(_point(f"comtrade:IN:import:{code}", period, value, "USD per tonne"))
    return points


def indicator_points(today: date) -> list[dict]:
    points = []
    rng = random.Random(7)
    shared = (("usd_inr", "INR per USD", 79.0, 0.09), ("crude_oil", "USD per barrel", 82.0, 0.15))
    for i, period in enumerate(_months(today)):
        for name, unit, base, step in shared:
            points.append(_point(f"indicator:all:{name}", period,
                                 base + step * i + rng.gauss(0, base * 0.01), unit))
        for chemical, base in (("caustic_soda", 128), ("soda_ash", 119),
                               ("acetic_acid", 112), ("methanol", 134)):
            points.append(_point(f"indicator:{chemical}:wholesale_price_index", period,
                                 base * (1 + 0.003 * i) + rng.gauss(0, 1.5),
                                 "index, 2011-12 = 100"))
    sizes = {"caustic_soda": (5200, 4300, 4100), "soda_ash": (4400, 3600, 4200),
             "acetic_acid": (260, 190, 1100), "methanol": (480, 280, 2600)}
    for chemical, (capacity, production, use) in sizes.items():
        for back in range(5, 0, -1):
            factor = 1 - 0.035 * back
            for name, size in (("capacity", capacity), ("production", production),
                               ("consumption", use)):
                points.append(_point(f"indicator:{chemical}:{name}", str(today.year - back),
                                     size * factor, "thousand tonnes"))
    return points


def news(today: date) -> list[dict]:
    headlines = (
        ("methanol", "Methanol plant fire halts output at a mock producer", 4),
        ("caustic_soda", "Anti-dumping duty review on caustic soda announced (mock)", 9),
        ("soda_ash", "Soda ash demand rises ahead of festive glass orders (mock)", 12),
        ("acetic_acid", "Shipping delays disrupt acetic acid supply (mock)", 6),
        ("caustic_soda", "New caustic soda capacity to be commissioned next year (mock)", 20),
    )
    items = []
    for i, (chemical, title, days) in enumerate(headlines):
        item = gdelt.manual_item(f"[MOCK] {title}", f"https://example.com/mock/{i}",
                                 str(today - timedelta(days=days)), chemical, "mock data")
        items.append(item)
    return items


MESSAGE = """From: Mock Traders
Sir, caustic soda flakes industrial grade Rs 42.75/kg ex Gujarat, India, GST extra.
Qty 20 MT, payment 30 days."""
