import os
from pathlib import Path
from dotenv import load_dotenv
from fastapi import FastAPI
from pydantic import BaseModel
from google import genai
from google.genai import types

from fastapi.middleware.cors import CORSMiddleware

from langsmith import traceable

load_dotenv(Path(__file__).resolve().parent.parent / ".env")

GEMINI_MODEL = os.environ["GEMINI_MODEL"]
FILE_SEARCH_STORE = os.environ["GEMINI_FILE_SEARCH_STORE"]

client = genai.Client()
app = FastAPI(title="Drug Label RAG")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_methods=["POST"],
    allow_headers=["*"],
)

SYSTEM = (
    "You answer questions using only the drug labels provided by the file search tool. "
    "If the labels do not contain the answer, say: 'I can't find that in the drug labels I have.' "
    "Do not use outside knowledge."
)

class Message(BaseModel):
    role: str   # "user" or "assistant"
    text: str

class Question(BaseModel):
    question: str
    history: list[Message] = []


@traceable(name="answer_question")
def answer_question(question: str, history: list[Message]) -> dict:

    contents = [
        types.Content(
            role="model" if m.role == "assistant" else "user",
            parts=[types.Part(text=m.text)],
        )
        for m in history
    ]
    contents.append(types.Content(role="user", parts=[types.Part(text=question)]))

    response = client.models.generate_content(
        model=GEMINI_MODEL,
        contents=contents,
        config=types.GenerateContentConfig(
            temperature=0,
            system_instruction=SYSTEM,
            tools=[types.Tool(file_search=types.FileSearch(
                file_search_store_names=[FILE_SEARCH_STORE]
            ))],
        ),
    )
    sources = []
    grounding = response.candidates[0].grounding_metadata if response.candidates else None
    chunks = grounding.grounding_chunks if grounding else None
    if chunks:
        for chunk in chunks:
            ctx = chunk.retrieved_context
            if ctx is None:
                continue
            sources.append({"label": ctx.title, "text": ctx.text or ""})
    return {"answer": response.text or "", "sources": sources}


@app.post("/ask")
def ask(q: Question):
    return answer_question(q.question, q.history)