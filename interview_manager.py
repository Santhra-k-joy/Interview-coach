import time
import uuid
import os
from typing import Optional

from agents import Runner, SQLiteSession

from models import AnswerEvaluation, InterviewConfig, InterviewReport, QARecord
from interviewer_agent import interviewer_agent
from guardrail_agent import guardrail_agent
from evaluator_agent import evaluator_agent
from report_agent import report_agent
from notifier_agent import notifier_agent


class InterviewManager:
    def __init__(self, config: InterviewConfig):
        self.config = config
        # Real conversational memory for the interviewer, so follow-ups build on prior answers
        self.session = SQLiteSession(f"interview-{uuid.uuid4()}")
        self.records: list[QARecord] = []
        self.current_question: Optional[str] = None
        self.question_started_at: Optional[float] = None
        self.pending_record: QARecord | None = None

    async def start(self) -> str:
        profile = (
            f"Candidate profile: role={self.config.role}, domain={self.config.domain}, "
            f"experience_level={self.config.experience_level}. "
            f"Ask question 1 of {self.config.num_questions}."
        )
        result = await Runner.run(interviewer_agent, profile, session=self.session, max_turns=3)
        self.current_question = str(result.final_output)
        self.question_started_at = time.monotonic()
        return self.current_question

    async def submit_answer(self, answer: str) -> tuple[Optional[str], bool, Optional[str]]:
        """Returns (next_question_or_None, is_finished, guardrail_nudge_or_None)."""
        if len(self.records) >= self.config.num_questions:
            return None, True, None
        if self.pending_record is not None:
            return await self._advance_pending()
        time_taken = time.monotonic() - self.question_started_at if self.question_started_at else 0.0
        answer = answer.strip() or "(no answer given - time ran out)"

        guardrail_result = await Runner.run(
            guardrail_agent,
            f"Question: {self.current_question}\nCandidate message: {answer}",
            max_turns=3,
        )
        check = guardrail_result.final_output
        if not check.on_topic:
            self.question_started_at = time.monotonic()
            return None, False, f"Hmm, that doesn't look like an answer attempt ({check.reason}). Give it a shot!"

        eval_result = await Runner.run(
            evaluator_agent,
            f"Question: {self.current_question}\nAnswer: {answer}",
            max_turns=4,
        )
        evaluation: AnswerEvaluation = eval_result.final_output

        self.pending_record = QARecord(
            question=self.current_question,
            answer=answer,
            time_taken_seconds=time_taken,
            time_limit_seconds=self.config.time_per_answer_seconds,
            evaluation=evaluation,
        )
        return await self._advance_pending()

    async def _advance_pending(self) -> tuple[Optional[str], bool, Optional[str]]:
        record = self.pending_record
        assert record is not None
        if len(self.records) + 1 >= self.config.num_questions:
            self.records.append(record)
            self.pending_record = None
            return None, True, None

        result = await Runner.run(
            interviewer_agent,
            f"The candidate answered: {record.answer}\n\nAsk question {len(self.records) + 2} of {self.config.num_questions}.",
            session=self.session,
            max_turns=3,
        )
        self.records.append(record)
        self.pending_record = None
        self.current_question = str(result.final_output)
        self.question_started_at = time.monotonic()
        return self.current_question, False, None

    async def build_report(self) -> InterviewReport:
        transcript = "\n\n".join(
            f"Q{i + 1}: {r.question}\nA{i + 1}: {r.answer}\n"
            f"Eval: correctness={r.evaluation.correctness}, clarity={r.evaluation.clarity}, relevance={r.evaluation.relevance}, "
            f"depth={r.evaluation.depth}, "
            f"originality={r.evaluation.originality} ({r.evaluation.originality_reason})"
            for i, r in enumerate(self.records)
        )
        input_text = (
            f"Role: {self.config.role}\nDomain: {self.config.domain}\n"
            f"Experience level: {self.config.experience_level}\n\n"
            f"Transcript:\n{transcript}"
        )
        result = await Runner.run(report_agent, input_text, max_turns=3)
        return result.final_output

    async def notify(self, report_markdown: str) -> None:
        if not os.getenv("TELEGRAM_BOT_TOKEN") or not os.getenv("TELEGRAM_CHAT_ID"):
            return
        try:
            await Runner.run(notifier_agent, report_markdown, max_turns=3)
        except Exception:
            pass  # Telegram notification is best-effort; never block the report from showing


def format_report_markdown(report: InterviewReport, records: list[QARecord]) -> str:
    verified_strengths = []
    for strength in report.strengths:
        if strength.question_number > len(records):
            continue
        record = records[strength.question_number - 1]
        evidence = strength.evidence.strip()
        if not evidence or evidence not in record.answer:
            continue
        score = getattr(record.evaluation, strength.criterion)
        if score < 4:
            continue
        verified_strengths.append(
            f"- **Question {strength.question_number} · {strength.criterion.capitalize()} ({score}/5)**: “{evidence}”"
        )
    strengths = "\n".join(verified_strengths) or "No specific strengths could be verified from the submitted answers."
    weaknesses = "\n".join(f"- {w}" for w in report.weaknesses)
    questions = []
    for i, record in enumerate(records):
        feedback = report.per_question_feedback[i] if i < len(report.per_question_feedback) else ""
        questions.append(
            f"### Question {i + 1}\n\n**{record.question}**\n\n"
            f"**Your answer**\n\n{record.answer}\n\n"
            f"**Correctness:** {record.evaluation.correctness}/5 · **Clarity:** {record.evaluation.clarity}/5\n\n"
            f"{feedback}\n\n**Example answer**\n\n{record.evaluation.model_answer}"
        )
    per_q = "\n\n---\n\n".join(questions)
    next_steps = "\n".join(f"- {s}" for s in report.recommended_next_steps)
    return f"""# Interview Report

**Overall score:** {report.overall_score}/100
**Offer likelihood:** {report.offer_likelihood}

## Strengths
{strengths}

## Areas to improve
{weaknesses}

## Review your answers
{per_q}

## Originality check
{report.originality_summary}

## Recommended next steps
{next_steps}
"""
