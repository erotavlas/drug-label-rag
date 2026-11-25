import requests
from collections import Counter

CMS_URL = "https://data.cms.gov/data-api/v1/dataset/7e0b4365-fd63-4a29-8f5e-e0ac9f66a81b/data"
PAGE_SIZE = 5000
#TOP_N = 50

SUPPLY_WORDS = ["needle", "syringe", "strip", "lancet", "blood glucose", "blood sugar"]

def fetch_all_rows():
    rows = []
    offset = 0
    while True:
        params = {"filter[Mftr_Name]": "Overall", "size": PAGE_SIZE, "offset": offset}
        resp = requests.get(CMS_URL, params=params, timeout=60)
        resp.raise_for_status()
        page = resp.json()
        if not page:
            break
        rows += page
        offset += len(page)
        print(f"Fetched {len(rows)} rows so far")
    return rows


def top_generics(rows):
    totals = Counter()
    for r in rows:
        name = r["Gnrc_Name"].strip().lower()
        if "/" in name or any(word in name for word in SUPPLY_WORDS):
            continue
        totals[name] += int(r["Tot_Clms_2024"] or 0)
    return [name for name, _ in totals.most_common()]
    #return [name for name, _ in totals.most_common(TOP_N)]


if __name__ == "__main__":
    rows = fetch_all_rows()
    names = top_generics(rows)
    for i, name in enumerate(names, 1):
        print(i, name)