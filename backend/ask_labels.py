import os
from pathlib import Path
from dotenv import load_dotenv
from google import genai
from google.genai import types

load_dotenv(Path(__file__).resolve().parent.parent / ".env")

GEMINI_MODEL = os.environ["GEMINI_MODEL"]
FILE_SEARCH_STORE = os.environ["GEMINI_FILE_SEARCH_STORE"]

client = genai.Client()

question = "What is the maximum daily dose of metformin?"

response = client.models.generate_content(
    model=GEMINI_MODEL,
    contents=question,
    config=types.GenerateContentConfig(
        temperature=0,
        system_instruction=(
            "You answer questions using only the drug labels provided by the file search tool. "
            "If the labels do not contain the answer, say: 'I can't find that in the drug labels I have.' "
            "Do not use outside knowledge."
        ),        
        tools=[types.Tool(file_search=types.FileSearch(
            file_search_store_names=[FILE_SEARCH_STORE]
        ))]
    ),
)
print(response.text)

# Which label chunks the answer came from
grounding = response.candidates[0].grounding_metadata if response.candidates else None
chunks = grounding.grounding_chunks if grounding else None

if chunks:
    print("\nSources:")
    for i, chunk in enumerate(chunks, start=1):
        ctx = chunk.retrieved_context
        if ctx is None:
            continue
        print(f"\n[{i}] {ctx.title}")
        print((ctx.text or "")[:500]) # first 500 characters of the passage