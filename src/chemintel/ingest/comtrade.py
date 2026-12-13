"""India's monthly imports from the UN Comtrade public preview API (no key needed).

A trade unit value is import value divided by weight. It is not a price quote.
"""

import hashlib
import json
import urllib.parse
import urllib.request
from decimal import Decimal
from pathlib import Path

BASE = "https://comtradeapi.un.org/public/v1/preview/C/M/HS"
INDIA = 699


def url(hs_code: str, period: str) -> str:
    query = {"reporterCode": INDIA, "period": period, "cmdCode": hs_code,
             "flowCode": "M", "partnerCode": 0}
    return f"{BASE}?{urllib.parse.urlencode(query)}"


def _weight(row: dict):
    """Weight in kg and whether it was estimated.

    India often leaves netWgt empty and reports the weight as a quantity in kg
    (unit code 8).
    """
    for amount, unit, flag in (("netWgt", None, "isNetWgtEstimated"),
                               ("altQty", "altQtyUnitCode", "isAltQtyEstimated"),
                               ("qty", "qtyUnitCode", "isQtyEstimated")):
        if row.get(amount) and (unit is None or row.get(unit) == 8):
            return row[amount], bool(row.get(flag))
    return None, False


def parse(body: bytes, hs_code: str, period: str, source_url: str) -> dict | None:
    """Return one series point, or None when the month has no usable data."""
    payload = json.loads(body, parse_float=Decimal)
    if payload.get("error"):
        raise ValueError(f"Comtrade: {payload['error']}")
    rows = [r for r in payload.get("data") or []
            if str(r.get("cmdCode")) == hs_code and str(r.get("period")) == period
            and r.get("partner2Code") in (0, None) and r.get("motCode") in (0, None)
            and r.get("customsCode") in ("C00", None)]
    if not rows:
        return None
    if len(rows) > 1:
        raise ValueError(f"{hs_code} {period}: {len(rows)} total rows, expected one")
    value = rows[0].get("primaryValue")
    weight_kg, estimated = _weight(rows[0])
    if not value or not weight_kg or value <= 0 or weight_kg <= 0:
        return None
    unit_value = (Decimal(value) / Decimal(weight_kg) * 1000).quantize(Decimal("0.01"))
    return {
        "series_id": f"comtrade:IN:import:{hs_code}",
        "series_type": "trade_unit_value",
        "unit": "USD per tonne (CIF import unit value)",
        "period": f"{period[:4]}-{period[4:]}",
        "value": str(unit_value),
        "estimated": estimated,
        "source_url": source_url,
        "raw_sha256": hashlib.sha256(body).hexdigest(),
    }


def fetch(hs_code: str, period: str, raw_dir: Path) -> dict | None:
    """Download one month, keep the raw reply, and parse it."""
    address = url(hs_code, period)
    request = urllib.request.Request(address, headers={"User-Agent": "research-client"})
    with urllib.request.urlopen(request, timeout=30) as response:
        body = response.read()
    raw_dir.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha256(body).hexdigest()[:12]
    (raw_dir / f"{hs_code}_{period}_{digest}.json").write_bytes(body)
    return parse(body, hs_code, period, address)


def suppliers(body: bytes, hs_code: str, year: str, source_url: str, top: int = 5) -> list[dict]:
    """Largest supplier countries by import value, with each one's share of the total."""
    payload = json.loads(body)
    if payload.get("error"):
        raise ValueError(f"Comtrade: {payload['error']}")
    data = payload.get("data") or []
    if len(data) >= 500:
        raise ValueError("reply may be cut off at 500 rows")
    values, total = {}, None
    for r in data:
        if str(r.get("cmdCode")) != hs_code or not r.get("primaryValue"):
            continue
        if r.get("partnerCode") == 0:
            total = r["primaryValue"]
        else:
            name = r.get("partnerDesc") or f"country code {r.get('partnerCode')}"
            values[name] = values.get(name, 0) + r["primaryValue"]
    if not values:
        return []
    total = total or sum(values.values())
    largest = sorted(values.items(), key=lambda item: -item[1])[:top]
    return [{"hs_code": hs_code, "year": year, "country": name, "usd": round(value),
             "share_percent": round(value / total * 100, 1), "source_url": source_url}
            for name, value in largest]
