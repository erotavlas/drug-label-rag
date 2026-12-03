import os
import time
from pathlib import Path
from typing import Any, cast

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from google import genai
from google.genai import types, errors
from langsmith import traceable
from pydantic import BaseModel
from supabase import create_client

from backend.search import search

from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.util import get_remote_address
from slowapi.errors import RateLimitExceeded

load_dotenv(Path(__file__).resolve().parent.parent / ".env")

GEMINI_MODEL = os.environ["GEMINI_MODEL"]
TOP_K = 5  # how many chunks to give Gemini
MAX_TOOL_ROUNDS = 3  # stop Gemini searching forever

client = genai.Client()
supabase = create_client(os.environ["SUPABASE_URL"], os.environ["SUPABASE_SECRET_KEY"])
app = FastAPI(title="Drug Label RAG")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_methods=["POST"],
    allow_headers=["*"],
)

def client_ip(request: Request) -> str:
    """The visitor's real IP from Cloudflare, or the direct IP when running locally."""
    return request.headers.get("CF-Connecting-IP") or get_remote_address(request)


limiter = Limiter(key_func=client_ip)
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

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

SYSTEM = (
    "You answer questions about prescription drugs using official FDA drug labels. "
    "For any drug question, call search_drug_labels first; call it once per drug if several are asked about. "
    "Answer only from the numbered excerpts the tool returns, and cite each fact like [1] or [6]. "
    "If the excerpts don't contain the answer, say: 'I can't find that in the drug labels I have.' "
    "Do not use outside knowledge. "
    f"If a question doesn't say which drug it means, ask. You have labels for: {DRUG_LIST}. "
    "For greetings or thanks, reply briefly without searching."
)

SEARCH_TOOL = types.Tool(function_declarations=[
    types.FunctionDeclaration(
        name="search_drug_labels",
        description=(
            f"Searches official FDA drug labels for: {DRUG_LIST}. "
            "Use it for any question about these drugs' dosing, warnings, side effects, "
            "interactions or who should not take them. Call it once per drug if the "
            "question covers several drugs."
        ),
        parameters=types.Schema(
            type=types.Type.OBJECT,
            properties={
                "query": types.Schema(
                    type=types.Type.STRING,
                    description="A short search query that names the drug, e.g. 'ibuprofen maximum daily dose'.",
                ),
            },
            required=["query"],
        ),
    )
])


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


def run_search_tool(query: str, all_hits: list[dict]) -> str:
    """Run one search Gemini asked for. Adds the hits to all_hits and returns numbered excerpts."""
    hits = search(client, supabase, query, k=20)
    drugs = drugs_mentioned(query)
    if drugs:
        hits = [h for h in hits if h["drug_name"] in drugs]
    hits = hits[:TOP_K]
    if not hits:
        return "No matching drug label excerpts found."

    start = len(all_hits) + 1  # keep numbering going across searches: [1]-[5], then [6]-[10]
    all_hits.extend(hits)
    return "\n\n".join(
        f"{chunk_label(i, hit)}\n{hit['content']}" for i, hit in enumerate(hits, start=start)
    )


@traceable(run_type="llm", name="gemini_call")
def generate_with_retry(
    model: str,
    contents: list[types.Content],
    config: types.GenerateContentConfig,
) -> types.GenerateContentResponse:
    """Call Gemini, retrying up to 3 times if it's overloaded (503)."""
    for attempt in range(3):
        try:
            return client.models.generate_content(model=model, contents=contents, config=config)
        except errors.ServerError as e:
            if e.code != 503 or attempt == 2:
                raise  # not a busy error, or out of tries
            wait = 2 ** attempt  # 1s, then 2s
            print(f"Gemini busy, retrying in {wait}s...")
            time.sleep(wait)
    raise RuntimeError("unreachable")


@traceable(name="answer_question")
def answer_question(question: str, history: list[Message]) -> dict:
    # Chat history plus the new question, in Gemini's format
    contents = [
        types.Content(role="model" if m.role == "assistant" else "user", parts=[types.Part(text=m.text)])
        for m in history
    ]
    contents.append(types.Content(role="user", parts=[types.Part(text=question)]))

    config = types.GenerateContentConfig(temperature=0, system_instruction=SYSTEM, tools=[SEARCH_TOOL])
    all_hits: list[dict] = []  # every chunk from every search, numbered [1], [2], ...
    answer = "I can't find that in the drug labels I have."

    for _ in range(MAX_TOOL_ROUNDS + 1):
        response = generate_with_retry(model=GEMINI_MODEL, contents=contents, config=config)

        # No tool request means Gemini wrote its final answer
        if not response.function_calls:
            answer = response.text or answer
            break

        # Gemini asked for search(es): keep its request in the conversation...
        if response.candidates and response.candidates[0].content:
            contents.append(response.candidates[0].content)

        # ...run each search and send back the results
        parts = []
        for call in response.function_calls:
            query = str((call.args or {}).get("query", ""))
            result = run_search_tool(query, all_hits)
            parts.append(types.Part.from_function_response(name=call.name or "search_drug_labels", response={"result": result}))
        contents.append(types.Content(role="user", parts=parts))

    sources = [{"label": chunk_label(i, hit), "text": hit["content"]} for i, hit in enumerate(all_hits, start=1)]
    return {"answer": answer, "sources": sources}


@app.post("/ask")
@limiter.limit("10/minute")
def ask(request: Request, q: Question):
    try:
        return answer_question(q.question, q.history)
    except errors.APIError as e:
        if e.code in (429, 503):  # quota used up, or Gemini overloaded
            raise HTTPException(status_code=503, detail="Gemini is busy right now. Please try again in a minute.")
        raise  # any other error: show it as before