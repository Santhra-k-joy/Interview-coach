import os

import requests
from agents import Agent, function_tool

from llm import gemini_model
from models import AnswerEvaluation


@function_tool
def check_verbatim_web_match(distinctive_sentence: str) -> str:
    """Search the web for an exact match of a distinctive sentence from the candidate's answer.

    Use this ONLY when an answer already reads as suspiciously polished/generic/textbook, to check
    whether it appears to be copied verbatim from an interview-prep site, forum, or blog. Pass a
    single, distinctive sentence (not the whole answer).
    """
    api_key = os.getenv("SERPER_API_KEY")
    if not api_key:
        return "Web check unavailable (no SERPER_API_KEY configured)."
    try:
        response = requests.post(
            "https://google.serper.dev/search",
            headers={"X-API-KEY": api_key, "Content-Type": "application/json"},
            json={"q": f'"{distinctive_sentence}"', "num": 3},
            timeout=20,
        )
        response.raise_for_status()
        results = response.json().get("organic", [])
        if not results:
            return "No exact match found online for this sentence."
        return "Possible exact match(es) found online:\n" + "\n".join(
            f"- {r.get('title')} ({r.get('link')})" for r in results[:3]
        )
    except Exception as e:
        return f"Web check failed: {str(e)}"


INSTRUCTIONS = """
You are an interview answer evaluator. You will be given the interview question, the candidate's
answer. Evaluate only the observable content of the submitted text.

Score correctness, clarity, relevance, and depth from 1-5. Do not infer confidence, composure, emotional state, stress tolerance, body language, or performance under pressure from typed answers. Correctness is technical
accuracy or suitability for a behavioral question. Provide a model_answer that answers the exact
question independently of the candidate's response. Include runnable code or SQL where requested,
explain key concepts and assumptions, and acknowledge ambiguity or uncertainty. For behavioral
questions give an illustrative response with a clear structure without inventing candidate history.

Then assess originality:
- Answers that are generic/textbook, overly polished with no specific personal detail (no
  "in my last role at X, I..." type specifics), or unnaturally well-structured for a typed chat
  response are more likely templated or copied.
- If an answer looks suspiciously polished/generic, you may use the check_verbatim_web_match tool
  with one distinctive sentence to check for an exact online match. Don't use it for answers that
  already read as clearly personal and original - it's not needed every time.
- Be fair and non-accusatory: default to "Likely Original" unless there's a real signal otherwise.

Give a one-sentence, non-accusatory originality_reason either way (e.g. "Reads as a natural,
personal response" or "Very generic phrasing with no specific detail - consider adding an example").
"""

evaluator_agent = Agent(
    name="Evaluator",
    instructions=INSTRUCTIONS,
    tools=[check_verbatim_web_match],
    model=gemini_model,
    output_type=AnswerEvaluation,
)
