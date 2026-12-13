"""The price-checking agent: read a quote message, then verify a price before it is sent.

Rule-based on purpose, so every answer can be explained. It never guesses a price,
unit, delivery term or tax basis: what it cannot read stays blank.
"""

import re
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal

from .checker import PER_TONNE, Group, Rules
from . import language_model

CHEMICAL_WORDS = {
    "caustic_soda": ("caustic soda", "sodium hydroxide", "caustic", "lye"),
    "soda_ash": ("soda ash", "sodium carbonate"),
    "acetic_acid": ("acetic acid", "ethanoic acid", "glacial acetic"),
    "methanol": ("methanol", "methyl alcohol"),
}
UNITS = {"kg": "kg", "kgs": "kg", "kilo": "kg", "mt": "t", "t": "t", "ton": "t", "tonne": "t",
         "tons": "t", "tonnes": "t", "quintal": "quintal", "qtl": "quintal"}
_UNIT = r"(kgs?|kilo|mt|tonnes?|tons?|quintal|qtl|t)\b"
_NUMBER = r"(\d[\d,]*(?:\.\d+)?)"
_CURRENCY = r"(rs\.?|inr|₹|usd|us\$|\$)"
_PER = rf"(?:\s*/-)?\s*(?:/|per\s+)\s*{_UNIT}"
MONTH_NAMES = ("jan", "feb", "mar", "apr", "may", "jun",
               "jul", "aug", "sep", "oct", "nov", "dec")
COUNTRY_NAMES = {
    "India": ("India",), "China": ("China",), "United States": ("United States", "USA", "U.S.A."),
    "United Kingdom": ("United Kingdom", "UK", "U.K."), "United Arab Emirates": ("United Arab Emirates", "UAE"),
    "Germany": ("Germany",), "Japan": ("Japan",), "South Korea": ("South Korea", "Republic of Korea"),
    "Indonesia": ("Indonesia",), "Malaysia": ("Malaysia",), "Saudi Arabia": ("Saudi Arabia",),
    "Qatar": ("Qatar",), "Oman": ("Oman",), "Russia": ("Russia",), "Iran": ("Iran",),
    "Thailand": ("Thailand",), "Singapore": ("Singapore",), "Brazil": ("Brazil",),
    "Turkey": ("Turkey",), "France": ("France",), "Italy": ("Italy",),
}


@dataclass
class Extraction:
    fields: dict = field(default_factory=dict)
    assumed: list[str] = field(default_factory=list)   # filled by a stated default
    missing: list[str] = field(default_factory=list)   # not found, left blank
    notes: list[str] = field(default_factory=list)


def _find(pattern, text):
    return re.search(pattern, text, re.IGNORECASE)


def _date(text: str, today: date) -> date | None:
    try:
        if m := _find(r"\b(\d{4})-(\d{2})-(\d{2})\b", text):
            return date(int(m[1]), int(m[2]), int(m[3]))
        if m := _find(r"\b(\d{1,2})[/.-](\d{1,2})[/.-](\d{4})\b", text):
            return date(int(m[3]), int(m[2]), int(m[1]))  # day first, as written in India
        if m := _find(rf"\b(\d{{1,2}})(?:st|nd|rd|th)?\s+({'|'.join(MONTH_NAMES)})[a-z]*"
                      r"(?:\s+(\d{4}))?", text):
            month = MONTH_NAMES.index(m[2].lower()) + 1
            day = date(int(m[3] or today.year), month, int(m[1]))
            return day.replace(year=day.year - 1) if not m[3] and day > today else day
    except ValueError:
        return None
    return None


def extract(message: str, today: date) -> Extraction:
    """Read one supplier message (email or chat) into quote fields."""
    out = Extraction()
    f = out.fields
    text = " ".join(message.split())

    found = [c for c, words in CHEMICAL_WORDS.items()
             if any(_find(rf"\b{w}\b", text) for w in words)]
    f["chemical_id"] = found[0] if len(found) == 1 else ""
    if len(found) > 1:
        out.notes.append("more than one chemical is named: enter one quote for each")

    prices = [(m[1], m[2], m[3]) for m in re.finditer(
        rf"{_CURRENCY}\s*{_NUMBER}(?:{_PER})?", text, re.IGNORECASE)]
    if not prices:  # no currency word: accept only a number that has a unit after it
        prices = [("", m[1], m[2]) for m in re.finditer(
            rf"{_NUMBER}{_PER}", text, re.IGNORECASE)]
    currency, number, unit = prices[0] if prices else ("", "", "")
    if len(prices) > 1:
        out.notes.append("more than one price found: only the first was read")
    f["price"] = Decimal(number.replace(",", "")) if number else None
    mark = currency.lower().rstrip(".")
    f["currency"] = "USD" if mark in ("usd", "us$", "$") else "INR" if mark else ""
    f["unit"] = UNITS.get((unit or "").lower(), "")

    term = _find(r"\b(exw|fob|cif|dap|ddp)\b", text)
    ex = _find(r"\bex[- ]?(?:works)?\b", text)
    f["incoterm"] = term[1].upper() if term else "EXW" if ex else ""
    place = re.search(r"\b(?i:exw|fob|cif|dap|ddp|ex-works|ex works|ex)\s+([A-Z][a-zA-Z]+)", text)
    f["location"] = place[1] if place else ""

    if _find(r"(\+\s*gst|plus\s+gst|gst\s+extra|excl(?:uding|usive|\.)?\s*(?:of\s+)?gst|"
             r"tax(?:es)?\s+extra)", text):
        f["tax_included"] = False
    elif _find(r"(incl(?:uding|usive|\.)?\s*(?:of\s+)?gst|gst\s+incl|taxes?\s+included)", text):
        f["tax_included"] = True
    else:
        f["tax_included"] = None

    grade = _find(r"\b(industrial|technical|commercial|food|pharma)\b", text)
    f["grade"] = grade[1].lower() if grade else "industrial"
    if not grade:
        out.assumed.append("grade = industrial")

    percent = _find(r"(\d{2}(?:\.\d+)?)\s*%", text)
    chemical = f["chemical_id"]
    form = ""
    if chemical == "caustic_soda":
        if _find(r"\b(lye|solution|liquid)\b", text):
            form = f"solution {percent[1]}%" if percent else ""
        elif kind := _find(r"\b(flakes?|prills?|solid)\b", text):
            word = kind[1].lower()
            form = "solid flakes" if word.startswith("flake") else (
                "solid prills" if word.startswith("prill") else "solid")
    elif chemical == "soda_ash":
        if kind := _find(r"\b(light|dense)\b", text):
            form = kind[1].lower()
    elif chemical == "acetic_acid":
        if _find(r"\bglacial\b", text):
            form = f"glacial {percent[1] if percent else '99.8'}%"
            if not percent:
                out.assumed.append("concentration = 99.8%")
        elif percent:
            form = f"solution {percent[1]}%"
    elif chemical == "methanol":
        form = f"liquid {percent[1] if percent else '99.85'}%"
        if not percent:
            out.assumed.append("concentration = 99.85%")
    f["form"] = form

    quantity = _find(rf"(?<![/\d.])\b{_NUMBER}\s*(?:mt|tonnes?|tons?)\b", text)
    f["quantity_t"] = Decimal(quantity[1].replace(",", "")) if quantity else None
    terms = _find(r"\b(\d{1,3}\s*days|advance|against delivery)\b", text)
    f["payment_terms"] = terms[1].lower() if terms else ""

    f["observed_on"] = _date(text, today)
    if f["observed_on"] is None:
        f["observed_on"] = today
        out.assumed.append("quote date = today")
    country = next((name for name, aliases in COUNTRY_NAMES.items()
                    if any(_find(rf"\b{re.escape(alias)}\b", text) for alias in aliases)), "")
    f["country"] = country

    source = re.search(r"(?im)^\s*(?:from|supplier)\s*:\s*(.+)$", message)
    f["source"] = source[1].strip() if source else ""

    labels = {"chemical_id": "chemical", "price": "price", "currency": "currency", "unit": "unit",
              "incoterm": "delivery term", "location": "location", "form": "form",
              "tax_included": "tax basis", "source": "supplier", "country": "country"}
    out.missing = [label for name, label in labels.items() if f[name] in (None, "")]
    return out


def extract_with_local_model(message: str) -> Extraction:
    """Use a configured local LLM to suggest fields; never save its output directly."""
    raw = language_model.extract_quote(message)
    allowed_chemicals = set(CHEMICAL_WORDS)
    chemical = str(raw.get("chemical_id") or "").strip().casefold()
    chemical = chemical if chemical in allowed_chemicals else ""

    def decimal_field(name):
        value = raw.get(name)
        if value in (None, ""):
            return None
        try:
            number = Decimal(str(value).replace(",", ""))
            return number if number.is_finite() and number > 0 else None
        except Exception:
            return None

    def short_text(name, limit=160):
        value = raw.get(name)
        return " ".join(str(value).split())[:limit] if isinstance(value, str) else ""

    unit_text = short_text("unit", 24).casefold()
    currency = short_text("currency", 3).upper()
    incoterm = short_text("incoterm", 8).upper()
    day = None
    try:
        if raw.get("observed_on"):
            day = date.fromisoformat(str(raw["observed_on"]))
    except ValueError:
        day = None
    tax = raw.get("tax_included") if isinstance(raw.get("tax_included"), bool) else None
    fields = {
        "chemical_id": chemical,
        "grade": short_text("grade", 80),
        "form": short_text("form", 120),
        "country": short_text("country", 80),
        "location": short_text("location", 100),
        "observed_on": day,
        "price": decimal_field("price"),
        "currency": currency if re.fullmatch(r"[A-Z]{3}", currency) else "",
        "unit": UNITS.get(unit_text, ""),
        "incoterm": incoterm if incoterm in {"EXW", "FOB", "CIF", "DAP", "DDP"} else "",
        "tax_included": tax,
        "quantity_t": decimal_field("quantity_t"),
        "payment_terms": short_text("payment_terms", 100),
        "source": short_text("source", 160),
    }
    labels = {"chemical_id": "chemical", "price": "price", "currency": "currency",
              "unit": "unit", "incoterm": "delivery term", "location": "location",
              "form": "form", "tax_included": "tax basis", "source": "supplier",
              "country": "country"}
    missing = [label for name, label in labels.items() if fields[name] in (None, "")]
    if day is None:
        missing.append("quote date")
    if fields["quantity_t"] is None:
        fields["quantity_t"] = None
    return Extraction(fields=fields, missing=missing,
                      notes=["Suggested by a local language model. Confirm every field against the original message."])


@dataclass
class Verdict:
    status: str  # "OK", "REVIEW" or "BLOCK"
    reasons: list[str]
    per_tonne: Decimal


_SLIPS = (
    (Decimal(1000), "this looks like a price per kg entered as per tonne"),
    (Decimal("0.001"), "this looks like a price per tonne entered as per kg"),
    (Decimal(10), "a digit may be missing"),
    (Decimal("0.1"), "there may be an extra digit"),
    (Decimal(100), "this looks like a price per quintal or a slipped decimal point"),
)


def check_price(group: Group, price: Decimal, unit: str, rules: Rules = Rules()) -> Verdict:
    """Is it safe to send this price to a client? Judged against comparable quotes only."""
    if not price.is_finite() or price <= 0 or unit not in PER_TONNE:
        return Verdict("BLOCK", ["enter a positive price and a known unit"], Decimal(0))
    value = price * PER_TONNE[unit]
    if group.median is None:
        return Verdict("BLOCK", [f"fewer than {rules.min_quotes} comparable quotes: "
                                 "this price cannot be verified"], value)
    if not group.low <= value <= group.high:
        side = "below" if value < group.low else "above"
        reasons = [f"{value:,.2f} per tonne is {side} every comparable quote "
                   f"({group.low:,.2f} to {group.high:,.2f})"]
        for factor, meaning in _SLIPS:
            fixed = value * factor
            if group.low * Decimal("0.9") <= fixed <= group.high * Decimal("1.1"):
                reasons.append(f"{meaning}: did you mean {fixed:,.2f} per tonne?")
                break
        return Verdict("BLOCK", reasons, value)
    gap = (value - group.median) / group.median
    if abs(gap) > rules.outlier_fraction:
        return Verdict("REVIEW", [f"{abs(gap):.0%} {'below' if gap < 0 else 'above'} the median "
                                  f"of {group.median:,.2f}: needs a stated reason"], value)
    return Verdict("OK", [f"within the comparable quotes and {gap:+.1%} from the median "
                          f"of {group.median:,.2f}"], value)
