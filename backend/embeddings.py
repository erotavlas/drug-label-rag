import json
import os
from pathlib import Path

from dotenv import load_dotenv
from google import genai
from google.genai import types

from backend.chunk_labels import LABELS_DIR, label_to_chunks

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")

EMBED_MODEL = "gemini-embedding-001"
EMBED_DIMS = 768  # must match vector(768) in your Supabase table


def chunk_to_embed_text(row: dict) -> str:
    """Add the drug + section header so even a vague chunk knows what it's about."""
    brand = f" ({row['brand_name']})" if row["brand_name"] else ""
    return f"Drug: {row['drug_name']}{brand} | Section: {row['section']}\n{row['content']}"


if __name__ == "__main__":
    client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])

    path = sorted(LABELS_DIR.glob("*.json"))[0]
    data = json.loads(path.read_text(encoding="utf-8"))
    row = label_to_chunks(data["results"][0])[0]

    text = chunk_to_embed_text(row)
    print(text[:200], "...\n")

    result = client.models.embed_content(
        model=EMBED_MODEL,
        contents=text,
        config=types.EmbedContentConfig(
            task_type="RETRIEVAL_DOCUMENT",
            output_dimensionality=EMBED_DIMS,
        ),
    )

    if not result.embeddings or result.embeddings[0].values is None:
        raise RuntimeError("No embedding returned")

    vector = result.embeddings[0].values
    print("Length:", len(vector))
    print("First 5 numbers:", vector[:5])