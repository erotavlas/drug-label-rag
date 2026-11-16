import os
from pathlib import Path
from typing import Any, cast

from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from google import genai
from google.genai import types
from langsmith import traceable
from pydantic import BaseModel
from supabase import create_client

from search import search

load_dotenv(Path(__file__).resolve().parent.parent / ".env")

GEMINI_MODEL = os.environ["GEMINI_MODEL"]
TOP_K = 5  # how many chunks to give Gemini

SYSTEM = (
    "You answer questions about drugs using only the numbered drug label excerpts "
    "in the user's message. After each fact, cite the excerpt it came from, like [1] or [2]. "
    "If the excerpts do not contain the answer, say: 'I can't find that in the drug labels I have.' "
    "Do not use outside knowledge. "
    "If the question doesn't say which drug it means and the excerpts cover several drugs, ask which drug the user means instead of answering. "
)

client = genai.Client()
supabase = create_client(os.environ["SUPABASE_URL"], os.environ["SUPABASE_SECRET_KEY"])
app = FastAPI(title="Drug Label RAG")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_methods=["POST"],
    allow_headers=["*"],
)


class Message(BaseModel):
    role: str  # "user" or "assistant"
    text: str


class Question(BaseModel):
    question: str
    history: list[Message] = []


def load_known_drugs() -> dict[str, str]:
    """Map lowercase generic and brand names to the label's drug_name, e.g. 'lipitor' -> 'ATORVASTATIN CALCIUM'."""
    data = supabase.rpc("list_drugs").execute().data or []
    rows = cast(list[dict[str, Any]], data)
    known: dict[str, str] = {}
    for row in rows:
        name = str(row["drug_name"])
        known[name.split()[0].lower()] = name  # "METFORMIN HYDROCHLORIDE" -> "metformin"
        brand = row.get("brand_name")
        if brand:
            known[str(brand).split()[0].lower()] = name
    return known


KNOWN_DRUGS = load_known_drugs()
DRUG_LIST = ", ".join(sorted({n.split()[0].lower() for n in KNOWN_DRUGS.values()}))


def chunk_label(i: int, hit: dict) -> str:
    """Citation line for one chunk, e.g. [1] ibuprofen | warnings | set_id ... | 2024-05-01"""
    return (
        f"[{i}] {hit['drug_name']} | section: {hit['section']} | "
        f"set_id: {hit['set_id']} | effective: {hit['effective_date']}"
    )


def build_context(hits: list[dict]) -> str:
    """Turn the search results into numbered excerpts for the prompt."""
    blocks = [f"{chunk_label(i, hit)}\n{hit['content']}" for i, hit in enumerate(hits, start=1)]
    return "\n\n".join(blocks)


def drugs_mentioned(text: str) -> set[str]:
    lower = text.lower()
    return {name for word, name in KNOWN_DRUGS.items() if word in lower}


@traceable(name="answer_question")
def answer_question(question: str, history: list[Message]) -> dict:
    # 0. Which drug? Check the question, then recent user messages (for follow-ups)
    recent = " ".join(m.text for m in history[-4:] if m.role == "user")
    drugs = drugs_mentioned(question) or drugs_mentioned(recent)
    if not drugs:
        return {"answer": f"Which drug do you mean? I have labels for {DRUG_LIST}.", "sources": []}

    # 1. Retrieve: fetch extra chunks, keep only the drug(s) asked about
    hits = search(client, supabase, question, k=20)
    hits = [h for h in hits if h["drug_name"] in drugs][:TOP_K]

    # 2. Augment: put the chunks into the prompt
    contents = [
        types.Content(
            role="model" if m.role == "assistant" else "user",
            parts=[types.Part(text=m.text)],
        )
        for m in history
    ]
    prompt = f"Drug label excerpts:\n\n{build_context(hits)}\n\nQuestion: {question}"
    contents.append(types.Content(role="user", parts=[types.Part(text=prompt)]))

    # 3. Generate: Gemini answers from those chunks only (no file search tool any more)
    response = client.models.generate_content(
        model=GEMINI_MODEL,
        contents=contents,
        config=types.GenerateContentConfig(
            temperature=0,
            system_instruction=SYSTEM,
        ),
    )

    # Same {label, text} shape as before, so the React app keeps working
    sources = [
        {"label": chunk_label(i, hit), "text": hit["content"]}
        for i, hit in enumerate(hits, start=1)
    ]
    return {"answer": response.text or "", "sources": sources}


@app.post("/ask")
def ask(q: Question):
    return answer_question(q.question, q.history)