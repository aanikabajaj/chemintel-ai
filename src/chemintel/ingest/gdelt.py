"""News discovery through the GDELT DOC 2.0 API.

Only headlines and links are kept, never article text. A headline is context:
it is not verified here and it never changes a price or a forecast.
"""

import hashlib
import json
import re
import urllib.parse
import urllib.request
from pathlib import Path

BASE = "https://api.gdeltproject.org/api/v2/doc/doc"

TERMS = {
    "caustic_soda": ("caustic soda", "sodium hydroxide"),
    "soda_ash": ("soda ash", "sodium carbonate"),
    "acetic_acid": ("acetic acid",),
    "methanol": ("methanol",),
}
EVENTS = {
    "supply disruption": ("fire", "explosion", "blast", "outage", "shutdown", "shut down",
                          "force majeure", "strike", "leak", "halt", "closure"),
    "trade policy": ("anti-dumping", "antidumping", "tariff", "duty", "sanction", "quota",
                     "export ban", "import ban"),
    "capacity": ("new plant", "expansion", "capacity", "commission", "investment"),
    "price or market": ("price", "market", "demand", "supply"),
    "geopolitics": ("war", "conflict", "red sea", "hormuz", "blockade", "shipping"),
}
COUNTRIES = ("India", "China", "United States", "Russia", "Iran", "Saudi Arabia", "Qatar",
             "Oman", "Turkey", "Germany", "Japan", "Korea", "Malaysia", "Trinidad")


def url(chemical_id: str) -> str:
    phrase = " OR ".join(f'"{t}"' for t in TERMS[chemical_id])
    if len(TERMS[chemical_id]) > 1:
        phrase = f"({phrase})"
    query = {"query": f"{phrase} sourcelang:english", "mode": "ArtList", "format": "json",
             "maxrecords": 75, "timespan": "3months", "sort": "DateDesc"}
    return f"{BASE}?{urllib.parse.urlencode(query)}"


def _has(text: str, term: str) -> bool:
    # whole words, allowing a plural: "war" must not match "warning"
    return re.search(rf"\b{re.escape(term)}s?\b", text, re.IGNORECASE) is not None


def title_key(title: str) -> str:
    """The same story republished with different punctuation gets the same key."""
    return " ".join(re.findall(r"[a-z0-9]+", title.casefold()))


def tag(title: str, require_chemical: bool = True) -> dict | None:
    """Explainable tags from the headline alone; None if no chemical is named."""
    chemicals = {c: t for c, terms in TERMS.items() for t in terms if _has(title, t)}
    if require_chemical and not chemicals:
        return None
    matched = {kind: [w for w in words if _has(title, w)] for kind, words in EVENTS.items()}
    events = {kind: words for kind, words in matched.items() if words}
    return {
        "chemicals": sorted(chemicals),
        "countries": [c for c in COUNTRIES if _has(title, c)],
        "events": sorted(events),
        "why": "headline mentions " + ", ".join(sorted({*chemicals.values(), *(w for ws in events.values() for w in ws)})),
        "relevance": "likely" if events else "uncertain",
    }


def manual_item(title: str, link: str, published: str, chemical_id: str, user: str) -> dict:
    """A headline a person found and pasted in, tagged the same way."""
    title, link = " ".join(title.split()), link.strip()
    parts = urllib.parse.urlsplit(link)
    if not title or not user.strip():
        raise ValueError("a headline and your name are required")
    if parts.scheme not in ("http", "https") or not parts.netloc:
        raise ValueError("the link must start with http:// or https://")
    tags = tag(title, require_chemical=False)
    if chemical_id not in tags["chemicals"]:
        tags["chemicals"] = sorted([*tags["chemicals"], chemical_id])
    reason = f"added by {user.strip()}"
    matched = tags["why"] != "headline mentions "
    tags["why"] = f"{reason}; {tags['why']}" if matched else reason
    tags["relevance"] = "likely"  # a person judged it relevant
    return {"key": title_key(title), "title": title, "url": link, "domain": parts.netloc,
            "first_seen": published, "entered_by": user.strip(), **tags}


def parse(body: bytes) -> list[dict]:
    try:
        articles = json.loads(body).get("articles", [])
    except ValueError:
        # GDELT reports query and rate-limit problems as plain text
        raise ValueError(f"GDELT: {body[:120].decode(errors='replace')}") from None
    items, seen = [], set()
    for article in articles:
        title = " ".join(str(article.get("title", "")).split())
        link = str(article.get("url", ""))
        seen_date = str(article.get("seendate", ""))
        tags = tag(title)
        key = title_key(title)
        if not tags or key in seen or len(seen_date) < 8:
            continue
        if urllib.parse.urlsplit(link).scheme not in ("http", "https"):
            continue
        seen.add(key)
        items.append({
            "key": key, "title": title, "url": link,
            "domain": str(article.get("domain", "")),
            # the date GDELT first saw it, which may differ from publication
            "first_seen": f"{seen_date[:4]}-{seen_date[4:6]}-{seen_date[6:8]}",
            **tags,
        })
    return items


def fetch(chemical_id: str, raw_dir: Path) -> list[dict]:
    request = urllib.request.Request(url(chemical_id), headers={"User-Agent": "research-client"})
    with urllib.request.urlopen(request, timeout=60) as response:
        body = response.read()
    raw_dir.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha256(body).hexdigest()[:12]
    (raw_dir / f"{chemical_id}_{digest}.json").write_bytes(body)
    return parse(body)
