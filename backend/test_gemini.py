import os
from dotenv import load_dotenv
from google import genai

load_dotenv()  # reads GEMINI_API_KEY from .env

GEMINI_MODEL = os.environ["GEMINI_MODEL"]

client = genai.Client()
response = client.models.generate_content(
    model=GEMINI_MODEL,
    contents="In one sentence, what is metformin used for?",
)
print(response.text)