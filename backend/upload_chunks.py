import json
import sys
import time
import os
from pathlib import Path

from typing import Any, cast
from dotenv import load_dotenv
from google import genai
from google.genai import types
from supabase import create_client

from backend.chunk_labels import LABELS_DIR, label_to_chunks
from backend.embeddings import EMBED_DIMS, EMBED_MODEL, chunk_to_embed_text

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")

BATCH_SIZE = 50  # chunks sent to Gemini per request
PAUSE_SECONDS = 2  # breather between batches for the free tier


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


def get_uploaded_set_ids(supabase) -> set[str]:
    """Every set_id already in label_chunks. Supabase returns at most 1000 rows per request, so read in pages."""
    set_ids: set[str] = set()
    start = 0
    while True:
        data = supabase.table("label_chunks").select("set_id").range(start, start + 999).execute().data or []
        rows = cast(list[dict[str, Any]], data)
        set_ids.update(str(r["set_id"]) for r in rows)
        if len(rows) < 1000:
            return set_ids
        start += 1000


def delete_label_rows(supabase, set_id: str) -> None:
    """Remove every chunk for one label, so a forced re-upload starts clean."""
    supabase.table("label_chunks").delete().eq("set_id", set_id).execute()


if __name__ == "__main__":
    gemini = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
    supabase = create_client(os.environ["SUPABASE_URL"], os.environ["SUPABASE_SECRET_KEY"])

    force = "--force" in sys.argv
    uploaded = set() if force else get_uploaded_set_ids(supabase)

    all_rows = []
    for path in sorted(LABELS_DIR.glob("*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        label = data["results"][0]
        if label["set_id"] in uploaded:
            print(f"Skipping {path.name} (already uploaded)")
            continue
        if force:
            delete_label_rows(supabase, label["set_id"])
            print(f"Cleared old chunks for {path.name}")
        all_rows.extend(label_to_chunks(label))

    for start in range(0, len(all_rows), BATCH_SIZE):
        batch = all_rows[start:start + BATCH_SIZE]
        vectors = embed_texts(gemini, [chunk_to_embed_text(r) for r in batch])
        for row, vector in zip(batch, vectors):
            row["embedding"] = vector
        supabase.table("label_chunks").upsert(
            batch, on_conflict="set_id,section,chunk_index"
        ).execute()
        print(f"Uploaded {start + len(batch)} / {len(all_rows)}")
        time.sleep(PAUSE_SECONDS)

    print("Done")