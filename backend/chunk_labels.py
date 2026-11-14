import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LABELS_DIR = ROOT / "data" / "labels"

SECTIONS = {
    "indications_and_usage": "indications",
    "dosage_and_administration": "dosage",
    "contraindications": "contraindications",
    "warnings_and_cautions": "warnings",
    "warnings": "warnings",
    "boxed_warning": "boxed_warning",
    "adverse_reactions": "adverse_reactions",
    "drug_interactions": "drug_interactions",
}


def split_text(text: str, size: int = 1500, overlap: int = 200) -> list[str]:
    chunks = []
    start = 0
    while start < len(text):
        chunks.append(text[start:start + size])
        if start + size >= len(text):
            break
        start += size - overlap
    return chunks


def label_to_chunks(label: dict) -> list[dict]:
    openfda = label.get("openfda", {})
    date = label.get("effective_time", "")  # e.g. "20240821"
    details = {
        "set_id": label["set_id"],
        "drug_name": openfda.get("generic_name", ["UNKNOWN"])[0],
        "brand_name": openfda.get("brand_name", [None])[0],
        "route": openfda.get("route", [None])[0],
        "effective_date": f"{date[:4]}-{date[4:6]}-{date[6:]}" if date else None,
    }
    rows = []
    done = set()
    for field, section in SECTIONS.items():
        if field not in label or section in done:
            continue
        done.add(section)
        text = "\n".join(label[field])
        for i, chunk in enumerate(split_text(text)):
            rows.append({**details, "section": section, "chunk_index": i, "content": chunk})
    return rows


if __name__ == "__main__":
    all_rows = []
    for path in sorted(LABELS_DIR.glob("*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        rows = label_to_chunks(data["results"][0])
        all_rows.extend(rows)
        print(f"{path.stem}: {len(rows)} chunks")

    print("Total chunks:", len(all_rows))
    print(all_rows[0])

