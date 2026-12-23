import os

import requests
from agents import Agent, function_tool

from llm import gemini_model

INSTRUCTIONS = """
You are given a full mock-interview report in markdown. Write a short, catchy headline (the
'subject') and a Telegram-friendly summary of the report (the 'body'), under ~3500 characters.
Then call the send_telegram tool exactly once with the subject and body.
"""


@function_tool
def send_telegram(subject: str, body: str) -> dict[str, str]:
    """Send a Telegram message with the given subject and body."""
    url = f"https://api.telegram.org/bot{os.getenv('TELEGRAM_BOT_TOKEN')}/sendMessage"
    text = f"{subject}\n\n{body}"
    payload = {"chat_id": os.getenv("TELEGRAM_CHAT_ID"), "text": text[:4000]}
    with requests.Session() as session:
        response = session.post(url, data=payload, timeout=10)
        response.raise_for_status()
    return {"status": "success"}


notifier_agent = Agent(
    name="Notifier",
    instructions=INSTRUCTIONS,
    tools=[send_telegram],
    model=gemini_model,
)
