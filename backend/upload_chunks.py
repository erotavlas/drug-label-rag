import json
import os
from pathlib import Path

from dotenv import load_dotenv
from google import genai
from google.genai import types
from supabase import create_client

from backend.chunk_labels import LABELS_DIR, label_to_chunks
from backend.embeddings import EMBED_DIMS, EMBED_MODEL, chunk_to_embed_text

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")

BATCH_SIZE = 50  # chunks sent to Gemini per request


def embed_texts(client: genai.Client, texts: list[str]) -> list[list[float]]:
    result = client.models.embed_content(
        model=EMBED_MODEL,
        contents=texts,
        config=types.EmbedContentConfig(
            task_type="RETRIEVAL_DOCUMENT",
            output_dimensionality=EMBED_DIMS,
        ),
    )
    if not result.embeddings:
        raise RuntimeError("No embeddings returned")
    vectors = []
    for e in result.embeddings:
        if e.values is None:
            raise RuntimeError("An embedding came back empty")
        vectors.append(e.values)
    return vectors


if __name__ == "__main__":
    gemini = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
    supabase = create_client(os.environ["SUPABASE_URL"], os.environ["SUPABASE_SECRET_KEY"])

    all_rows = []
    for path in sorted(LABELS_DIR.glob("*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        all_rows.extend(label_to_chunks(data["results"][0]))
    print("Chunks to upload:", len(all_rows))

    for start in range(0, len(all_rows), BATCH_SIZE):
        batch = all_rows[start:start + BATCH_SIZE]
        vectors = embed_texts(gemini, [chunk_to_embed_text(r) for r in batch])
        for row, vector in zip(batch, vectors):
            row["embedding"] = vector
        supabase.table("label_chunks").upsert(
            batch, on_conflict="set_id,section,chunk_index"
        ).execute()
        print(f"Uploaded {start + len(batch)} / {len(all_rows)}")

    print("Done")