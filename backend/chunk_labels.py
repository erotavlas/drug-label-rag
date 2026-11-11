import json
from pathlib import Path

def split_text(text: str, size: int = 1500, overlap: int = 200) -> list[str]:
    chunks = []
    start = 0
    while start < len(text):
        chunks.append(text[start:start + size])
        if start + size >= len(text):
            break
        start += size - overlap
    return chunks

ROOT = Path(__file__).resolve().parent.parent
LABELS_DIR = ROOT / "data" / "labels"

for path in sorted(LABELS_DIR.glob("*.json")):
    data = json.loads(path.read_text(encoding="utf-8"))
    label = data["results"][0]
    text = "\n".join(label["dosage_and_administration"])
    chunks = split_text(text)
    print(f"{path.stem}: {len(text)} characters -> {len(chunks)} chunks")