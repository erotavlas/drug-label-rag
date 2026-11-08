from pathlib import Path
from dotenv import load_dotenv
from google import genai

load_dotenv(Path(__file__).resolve().parent.parent / ".env")
client = genai.Client()

for store in client.file_search_stores.list():
    if store.name is None:
        continue
    print(store.name, "|", store.display_name)
    for doc in client.file_search_stores.documents.list(parent=store.name):
        print("   ", doc.display_name)