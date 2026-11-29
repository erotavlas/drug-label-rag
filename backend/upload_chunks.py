import json
import re
import sys
import time
import os
from collections import Counter
from pathlib import Path

from typing import Any, cast
from dotenv import load_dotenv
from google import genai
from google.genai import errors, types
from supabase import create_client

from backend.chunk_labels import LABELS_DIR, label_to_chunks
from backend.embeddings import EMBED_DIMS, EMBED_MODEL, chunk_to_embed_text

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")

BATCH_SIZE = 25  # chunks sent to Gemini per request
TOKENS_PER_MINUTE = 25000  # free tier allows 30,000 embedding tokens a minute; stay a bit under
CHARS_PER_TOKEN = 4  # rough guess used to estimate tokens from text length
MAX_RETRIES = 5  # attempts per batch when Gemini says "too many requests" (429)
DEFAULT_RETRY_SECONDS = 60  # wait used when the 429 doesn't say how long to wait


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


def retry_seconds(error: errors.APIError) -> float:
    """How long Gemini asked us to wait, e.g. 'Please retry in 20.5s'. Falls back to DEFAULT_RETRY_SECONDS."""
    match = re.search(r"retry in ([\d.]+)s", str(error))
    return float(match.group(1)) + 2 if match else DEFAULT_RETRY_SECONDS


def embed_with_retry(client: genai.Client, texts: list[str]) -> list[list[float]]:
    """embed_texts, but on a 429 wait and try the same batch again (up to MAX_RETRIES times)."""
    for attempt in range(1, MAX_RETRIES + 1):
        try:
            return embed_texts(client, texts)
        except errors.ClientError as e:
            if e.code != 429 or attempt == MAX_RETRIES:
                raise
            wait = retry_seconds(e)
            print(f"Rate limited (429), waiting {wait:.0f}s then retrying (attempt {attempt}/{MAX_RETRIES})")
            time.sleep(wait)
    raise RuntimeError("unreachable")


def get_uploaded_counts(supabase) -> Counter:
    """How many chunks each set_id has in label_chunks. Supabase returns at most 1000 rows per request, so read in pages."""
    counts: Counter = Counter()
    start = 0
    while True:
        data = supabase.table("label_chunks").select("set_id").range(start, start + 999).execute().data or []
        rows = cast(list[dict[str, Any]], data)
        counts.update(str(r["set_id"]) for r in rows)
        if len(rows) < 1000:
            return counts
        start += 1000


def delete_label_rows(supabase, set_id: str) -> None:
    """Remove every chunk for one label, so a forced re-upload starts clean."""
    supabase.table("label_chunks").delete().eq("set_id", set_id).execute()


if __name__ == "__main__":
    gemini = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
    supabase = create_client(os.environ["SUPABASE_URL"], os.environ["SUPABASE_SECRET_KEY"])

    force = "--force" in sys.argv
    uploaded = Counter() if force else get_uploaded_counts(supabase)

    all_rows = []
    for path in sorted(LABELS_DIR.glob("*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        label = data["results"][0]
        chunks = label_to_chunks(label)
        have = uploaded[label["set_id"]]
        if have >= len(chunks):
            print(f"Skipping {path.name} (already uploaded)")
            continue
        if have:
            # A run stopped partway through this label: upload all its chunks again (upsert overwrites)
            print(f"Re-uploading {path.name} (only {have} of {len(chunks)} chunks in Supabase)")
        if force:
            delete_label_rows(supabase, label["set_id"])
            print(f"Cleared old chunks for {path.name}")
        all_rows.extend(chunks)

    for start in range(0, len(all_rows), BATCH_SIZE):
        batch = all_rows[start:start + BATCH_SIZE]
        texts = [chunk_to_embed_text(r) for r in batch]
        vectors = embed_with_retry(gemini, texts)
        for row, vector in zip(batch, vectors):
            row["embedding"] = vector
        supabase.table("label_chunks").upsert(
            batch, on_conflict="set_id,section,chunk_index"
        ).execute()
        print(f"Uploaded {start + len(batch)} / {len(all_rows)}")
        # Pause long enough that this batch's tokens fit in the per-minute budget
        batch_tokens = sum(len(t) for t in texts) / CHARS_PER_TOKEN
        time.sleep(batch_tokens / TOKENS_PER_MINUTE * 60)

    print("Done")