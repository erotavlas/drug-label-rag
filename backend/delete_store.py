import sys
from pathlib import Path
from dotenv import load_dotenv
from google import genai

load_dotenv(Path(__file__).resolve().parent.parent / ".env")
client = genai.Client()

if len(sys.argv) != 2:
    print("Usage: python backend\\delete_store.py fileSearchStores/druglabels-rjzyi668bitf")
    sys.exit(1)

name = sys.argv[1]
client.file_search_stores.delete(name=name, config={"force": True})
print("Deleted", name)