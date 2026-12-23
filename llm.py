import os

from dotenv import load_dotenv
from openai import AsyncOpenAI
from agents import OpenAIChatCompletionsModel
from pathlib import Path
from rate_limit import GeminiQuotaClient, QuotaLedger

load_dotenv(override=True)

# Google Gemini via its OpenAI-compatible endpoint (GOOGLE_BASE_URL / GOOGLE_API_KEY from .env)
ledger = QuotaLedger(os.getenv("GEMINI_QUOTA_DB", str(Path(__file__).with_name("quota.sqlite3"))))
google_client = AsyncOpenAI(
    base_url=os.getenv("GOOGLE_BASE_URL", "https://generativelanguage.googleapis.com/v1beta/openai"),
    api_key=os.getenv("GOOGLE_API_KEY"),
    timeout=60.0,
    max_retries=0,
    http_client=GeminiQuotaClient(ledger, timeout=60.0),
)
gemini_model = OpenAIChatCompletionsModel(model="gemini-3.5-flash-lite", openai_client=google_client)

TIME_OPTIONS = {"Untimed": None, "30 seconds": 30, "60 seconds": 60, "120 seconds": 120, "300 seconds": 300}
