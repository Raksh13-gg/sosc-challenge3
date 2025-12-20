import os
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
PDF_PATH = DATA_DIR / "hr_policy.pdf"

MARKDOWN_DIR = DATA_DIR / "markdown"
MARKDOWN_FILE = MARKDOWN_DIR / "hr_policy.md"

CHROMA_DIR = DATA_DIR / "chroma"
CHROMA_COLLECTION_NAME = "hr_policies"

CACHE_FILE = DATA_DIR / "cache.json"

GROQ_API_KEY = os.getenv("GROQ_API_KEY")  # or other LLM key
LLM_MODEL = os.getenv("LLM_MODEL", "llama-3.1-8b-instant")
