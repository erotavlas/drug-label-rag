import os
import time
from google.genai import types

from backend.main import GEMINI_MODEL, answer_question, client

FILE_SEARCH_STORE = os.environ["GEMINI_FILE_SEARCH_STORE"]

OLD_SYSTEM = (
    "You answer questions using only the drug labels provided by the file search tool. "
    "If the labels do not contain the answer, say: 'I can't find that in the drug labels I have.' "
    "Do not use outside knowledge."
)

QUESTIONS = [
    # The labels should answer these
    "What is the maximum daily dose of ibuprofen?",
    "What is the usual starting dose of metformin?",
    "Does ramipril have a boxed warning, and what does it say?",
    "What are the common side effects of atorvastatin?",
    "Who should not take amoxicillin?",
    "Can metformin be used in patients with kidney problems?",
    "What drugs interact with atorvastatin?",
    # The labels should NOT answer these (expect a refusal)
    "What is the dose of aspirin?",
    "How much does ibuprofen cost?",
    "Is ramipril better than lisinopril?",
]


def old_answer(question: str) -> str:
    """The Module 1 way: Gemini searches its own File Search store."""
    response = client.models.generate_content(
        model=GEMINI_MODEL,
        contents=question,
        config=types.GenerateContentConfig(
            temperature=0,
            system_instruction=OLD_SYSTEM,
            tools=[types.Tool(file_search=types.FileSearch(
                file_search_store_names=[FILE_SEARCH_STORE]
            ))],
        ),
    )
    return response.text or ""


if __name__ == "__main__":
    for n, question in enumerate(QUESTIONS, start=1):
        print("=" * 80)
        print(f"Q{n}: {question}")

        print("\n--- OLD (Gemini File Search) ---")
        print(old_answer(question))

        new = answer_question(question, [])
        print("\n--- NEW (your Supabase search) ---")
        print(new["answer"])
        print("Sources:")
        for source in new["sources"]:
            print("  ", source["label"])
        print()
        time.sleep(10)