import os
import sys
from pathlib import Path

from dotenv import load_dotenv
from google import genai
from google.genai import types
from supabase import create_client

from embeddings import EMBED_DIMS, EMBED_MODEL

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")


def embed_query(client: genai.Client, question: str) -> list[float]:
    result = client.models.embed_content(
        model=EMBED_MODEL,
        contents=question,
        config=types.EmbedContentConfig(
            task_type="RETRIEVAL_QUERY",
            output_dimensionality=EMBED_DIMS,
        ),
    )
    if not result.embeddings or result.embeddings[0].values is None:
        raise RuntimeError("No embedding returned")
    return result.embeddings[0].values


def search(gemini, supabase, question: str, k: int = 5) -> list[dict]:
    vector = embed_query(gemini, question)
    response = supabase.rpc(
        "match_label_chunks", {"query_embedding": vector, "match_count": k}
    ).execute()
    return response.data


if __name__ == "__main__":
    gemini = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
    supabase = create_client(os.environ["SUPABASE_URL"], os.environ["SUPABASE_SECRET_KEY"])

    question = " ".join(sys.argv[1:]) or "What is the maximum daily dose of ibuprofen?"
    print("Q:", question, "\n")
    for hit in search(gemini, supabase, question):
        print(f"{hit['similarity']:.3f}  {hit['drug_name']} | {hit['section']} #{hit['chunk_index']}")
        print("   ", hit["content"][:150], "...\n")