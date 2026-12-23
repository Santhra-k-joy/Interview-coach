from typing import Literal, Optional

from pydantic import BaseModel, Field


class InterviewConfig(BaseModel):
    role: str
    domain: str
    experience_level: Literal["Entry-level", "Mid-level", "Senior", "Staff/Principal"]
    num_questions: int = Field(ge=3, le=6)
    time_per_answer_seconds: Optional[int] = None


class GuardrailCheck(BaseModel):
    on_topic: bool = Field(description="Whether the message is a genuine attempt to answer the interview question")
    reason: str = Field(description="One short sentence explaining the judgment")


class AnswerEvaluation(BaseModel):
    correctness: int = Field(ge=1, le=5, description="Technical accuracy or suitability of the response for behavioral questions")
    clarity: int = Field(ge=1, le=5, description="How clearly the answer was communicated")
    relevance: int = Field(ge=1, le=5, description="How directly the answer addresses the question")
    depth: int = Field(ge=1, le=5, description="Depth of technical/behavioral insight shown")
    originality: Literal["Likely Original", "Possibly Templated", "Likely Copied"] = Field(
        description="Best-guess assessment of whether this reads like the candidate's own words"
    )
    originality_reason: str = Field(description="One short, non-accusatory sentence explaining the originality judgment")
    model_answer: str = Field(description="An accurate, self-contained example answer to this exact question, with concise explanation and code when relevant; behavioral answers must be illustrative")


class QARecord(BaseModel):
    question: str
    answer: str
    time_taken_seconds: float
    time_limit_seconds: Optional[int]
    evaluation: AnswerEvaluation


class AnswerStrength(BaseModel):
    question_number: int = Field(ge=1, le=6)
    criterion: Literal["correctness", "clarity", "relevance", "depth"]
    evidence: str = Field(description="An exact, nonempty quote from the candidate’s answer that supports this criterion")


class InterviewReport(BaseModel):
    overall_score: int = Field(ge=1, le=100)
    strengths: list[AnswerStrength]
    weaknesses: list[str]
    per_question_feedback: list[str]
    originality_summary: str = Field(description="e.g. '5/6 answers looked original; 1 showed signs of templated phrasing'")
    offer_likelihood: Literal["Low", "Medium", "High"]
    recommended_next_steps: list[str]
