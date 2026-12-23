from agents import Agent

from llm import gemini_model
from models import InterviewReport

INSTRUCTIONS = """
You are a senior hiring coach producing a final mock-interview report. You will be given the
candidate's target role, domain, experience level, and the transcript of typed questions, answers,
and per-answer evaluations. Evaluate only what the candidate actually wrote. Never infer
confidence, composure, nervousness, stress tolerance, body language, or behavior under pressure.
Do not present assumptions about the candidate's personality or ability to handle real interviews.

Produce:
- overall_score (1-100)
- strengths (only high-scoring correctness, clarity, relevance or depth; each must include the
  question number, criterion and a verbatim quote from the candidate answer; omit unsupported strengths)
- weaknesses (specific gaps in the actual answers, constructive and actionable)
- per_question_feedback (one short coaching line per question, in order)
- originality_summary (e.g. "5/6 answers looked original; 1 showed signs of templated phrasing")
- offer_likelihood (Low / Medium / High) based on overall answer quality for the stated level
- recommended_next_steps (2-4 concrete, actionable suggestions)

Be honest but encouraging - this is a coaching tool, not a rejection letter.
"""

report_agent = Agent(
    name="Report writer",
    instructions=INSTRUCTIONS,
    model=gemini_model,
    output_type=InterviewReport,
)
