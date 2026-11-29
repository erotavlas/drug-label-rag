import json
import os
import time
import requests
from collections import Counter

CMS_URL = "https://data.cms.gov/data-api/v1/dataset/7e0b4365-fd63-4a29-8f5e-e0ac9f66a81b/data"
PAGE_SIZE = 5000
#TOP_N = 50

SUPPLY_WORDS = ["needle", "syringe", "strip", "lancet", "blood glucose", "blood sugar"]
ABBREVIATIONS = {"hcl": "hydrochloride"}

OPENFDA_URL = "https://api.fda.gov/drug/label.json"
LABELS_DIR = os.path.join("data", "labels")
TARGET = 50            # stop once this many labels are saved
PAUSE_SECONDS = 0.5    # wait between openFDA requests (limit is 240 per minute without a key)
FETCH_LIMIT = 10       # labels asked for per search, so combination products can be skipped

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


def clean_name(name):
    name = name.split(",")[0].strip().lower()
    words = [str(ABBREVIATIONS.get(word, word)) for word in name.split()]
    return " ".join(words)


def top_generics(rows):
    totals = Counter()
    for r in rows:
        name = r["Gnrc_Name"].strip().lower()
        if "/" in name or any(word in name for word in SUPPLY_WORDS):
            continue
        name = clean_name(name)
        totals[name] += int(r["Tot_Clms_2024"] or 0)
    return [name for name, _ in totals.most_common()]
    #return [name for name, _ in totals.most_common(TOP_N)]


def label_path(name):
    # "metformin hydrochloride" -> data/labels/metformin_hydrochloride.json
    return os.path.join(LABELS_DIR, name.replace(" ", "_") + ".json")


def already_saved(name):
    # The first 5 labels were saved under the bare first word (metformin.json),
    # so check that name too.
    first_word = name.split()[0]
    return os.path.exists(label_path(name)) or os.path.exists(label_path(first_word))


def saved_set_ids():
    # set_ids of every label already in data/labels, so the same label is never saved twice
    ids = set()
    for filename in os.listdir(LABELS_DIR):
        if filename.endswith(".json"):
            with open(os.path.join(LABELS_DIR, filename), encoding="utf-8") as f:
                ids.add(json.load(f)["results"][0]["set_id"])
    return ids


def is_single_drug(generic_name):
    # Combination products look like "A AND B", "A/B" or "A-B".
    # A short part after a dash is a biosimilar suffix ("INSULIN GLARGINE-YFGN"), so that's allowed.
    name = generic_name.upper()
    if " AND " in name or "/" in name:
        return False
    return all(len(part.strip()) <= 4 for part in name.split("-")[1:])


def fetch_label(term):
    # Returns the openFDA response for one prescription label, or None if there is none.
    search = f'openfda.generic_name:"{term}" AND openfda.product_type:"HUMAN PRESCRIPTION DRUG"'
    resp = requests.get(OPENFDA_URL, params={"search": search, "limit": FETCH_LIMIT}, timeout=60)
    time.sleep(PAUSE_SECONDS)
    if resp.status_code == 404:  # openFDA answers 404 when nothing matches
        return None
    resp.raise_for_status()
    data = resp.json()
    # The search also matches combination products ("LISINOPRIL AND HYDROCHLOROTHIAZIDE"),
    # so keep the first single-drug label.
    for label in data["results"]:
        generic_names = label.get("openfda", {}).get("generic_name", [])
        if generic_names and all(is_single_drug(g) for g in generic_names):
            return {"meta": data["meta"], "results": [label]}
    return None


if __name__ == "__main__":
    rows = fetch_all_rows()
    names = top_generics(rows)
    print(f"Ranked {len(names)} drugs")

    os.makedirs(LABELS_DIR, exist_ok=True)
    seen_ids = saved_set_ids()
    saved = 0
    skipped = []

    for rank, name in enumerate(names, 1):
        if saved >= TARGET:
            break

        if already_saved(name):
            saved += 1
            print(f"{rank}. {name}: already saved ({saved}/{TARGET})")
            continue

        # Try the full name first, then just the first word
        term = name
        data = fetch_label(term)
        if data is None and " " in name:
            term = name.split()[0]
            data = fetch_label(term)

        if data is None:
            skipped.append((rank, name, "no single-drug prescription label on openFDA"))
            print(f"{rank}. {name}: skipped, no label")
            continue

        label = data["results"][0]
        if label["set_id"] in seen_ids:
            skipped.append((rank, name, f"same label as a drug already saved (searched '{term}')"))
            print(f"{rank}. {name}: skipped, duplicate label")
            continue

        with open(label_path(name), "w", encoding="utf-8") as f:
            json.dump({"meta": data["meta"], "results": [label]}, f, indent=2)
        seen_ids.add(label["set_id"])
        saved += 1
        note = "" if term == name else f" (found by searching '{term}')"
        print(f"{rank}. {name}: saved ({saved}/{TARGET}){note}")

    print(f"\nDone: {saved} labels in {LABELS_DIR}")
    print(f"Skipped {len(skipped)} drugs:")
    for rank, name, reason in skipped:
        print(f"  {rank}. {name}: {reason}")