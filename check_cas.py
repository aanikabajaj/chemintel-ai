"""Check catalogue CAS numbers against PubChem's public database (about 143 small requests)."""

import csv
import json
import re
import ssl
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
# verification stays on, using the standard certifi bundle (Windows may lack the root)
import certifi

CONTEXT = ssl.create_default_context(cafile=certifi.where())
BASE = "https://pubchem.ncbi.nlm.nih.gov/rest/pug/compound/name"


def get(path: str):
    request = urllib.request.Request(f"{BASE}/{path}", headers={"User-Agent": "research-client"})
    with urllib.request.urlopen(request, timeout=60, context=CONTEXT) as response:
        return json.loads(response.read())


def norm(text: str) -> str:
    text = text.casefold().replace("aluminium", "aluminum").replace("sulphur", "sulfur")
    return re.sub(r"[^a-z0-9]", "", text)


def check(name: str, cas: str) -> tuple[str, str]:
    try:
        props = get(f"{urllib.parse.quote(cas)}/property/Title/JSON")["PropertyTable"]["Properties"]
    except urllib.error.HTTPError as error:
        return "not found", f"PubChem has no compound for {cas} (HTTP {error.code})"
    title = props[0]["Title"]
    if norm(title) == norm(name):
        return "matches", title
    time.sleep(0.3)
    try:
        listed = get(f"{urllib.parse.quote(cas)}/synonyms/JSON")["InformationList"]["Information"][0]["Synonym"]
    except (urllib.error.HTTPError, KeyError):
        listed = []
    if any(norm(s) == norm(name) for s in listed):
        return "matches", f"{name} is a listed synonym of {title}"
    return "check", f"PubChem calls {cas} '{title}'"


def main():
    path = ROOT / "data/seed/catalogue.csv"
    with open(path, newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    report, failures = [], 0
    for row in rows:
        try:
            status, note = check(row["name"], row["cas_number"])
            failures = 0
        except (urllib.error.URLError, TimeoutError) as error:
            failures += 1
            if failures == 3:
                sys.exit(f"Stopped: cannot reach PubChem ({error}). Nothing was changed.")
            continue
        row["identifier_status"] = {"matches": "matches PubChem"}.get(status, status)
        report.append({"name": row["name"], "cas_number": row["cas_number"],
                       "result": status, "note": note})
        print(f"{status:11} {row['name']} ({row['cas_number']}): {note}", flush=True)
        time.sleep(0.3)  # PubChem asks for at most 5 requests a second
    with open(path, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    out = ROOT / "data/processed/cas_check.csv"
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(report[0]))
        writer.writeheader()
        writer.writerows(report)


if __name__ == "__main__":
    sys.exit(main())
