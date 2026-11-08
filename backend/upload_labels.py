import os, time
from pathlib import Path
from dotenv import load_dotenv
from google import genai

load_dotenv()
client = genai.Client()
LABELS_DIR = Path(__file__).resolve().parent.parent / "data" / "labels"

store = client.file_search_stores.create(config={"display_name": "drug-labels"})
print("Store name:", store.name)

for path in LABELS_DIR.glob("*.json"):
    if store.name is None:
        continue
    op = client.file_search_stores.upload_to_file_search_store(
        file=str(path),
        file_search_store_name=store.name,
        config={"display_name": path.stem},
    )
    while not op.done:  # wait for Gemini to index the file
        time.sleep(3)
        op = client.operations.get(op)
    print("Uploaded", path.name)