"""Claude grader: per-criterion points/level, verbatim evidence (validated), rationale, confidence."""
from __future__ import annotations

import re

from pydantic import BaseModel, Field

from ..anchors import ANCHOR_TAGS, AnchorConfig, GradedAnchor, render_claude, select_anchors
from ..llm import ResponseTruncated, StructuredLLM, estimate_cost, with_retries
from ..prompts import GRADER_SYSTEM, GRADER_USER, neutralize, render_question
from ..rubric import Question, Rubric
from .base import CriterionGrade, GraderResult


class CriterionJudgment(BaseModel):
    criterion_id: str
    met: bool | None = Field(default=None, description="binary criteria only")
    level: str | None = Field(default=None, description="choice criteria only: exact level label")
    score: float | None = Field(default=None, description="score criteria only")
    evidence: list[str] = Field(default_factory=list, description="verbatim substrings of the student answer")
    rationale: str
    confidence: float = Field(ge=0, le=1)


class GradeOutput(BaseModel):
    judgments: list[CriterionJudgment]


_SUBS = {"\u200b": "", "‘": "'", "’": "'", "“": '"', "”": '"', "–": "-", "—": "-", " ": " "}


def _norm(s: str) -> str:
    for k, v in _SUBS.items():
        s = s.replace(k, v)
    return re.sub(r"\s+", " ", s).strip().casefold()


def validate_quotes(answer: str, quotes: list[str]) -> list[str]:
    """Return the quotes that are NOT substrings of the answer (whitespace/case/smart-quote insensitive).

    A quote may use '...' or an ellipsis to skip text; each fragment must appear.
    """
    hay = _norm(answer)
    bad = []
    for q in quotes:
        frags = [f for f in re.split(r"\.\.\.|…", q) if _norm(f)]
        if not frags or any(_norm(f) not in hay for f in frags):
            bad.append(q)
    return bad


GRADE_MAX_TOKENS = 4096
EXPECTED_GRADE_OUTPUT_TOKENS = 1500  # typical output size, used for whole-run estimates (per-call gates use max_tokens)
# A points checklist can have dozens of independently earnable criteria in one question; each judgment (quote, rationale, confidence)
# needs output room, and a response cut off at max_tokens is a grader error. Up to BASE_CRITERIA criteria the limits above are unchanged.
BASE_CRITERIA = 16
TOKENS_PER_CRITERION = 256
EXPECTED_TOKENS_PER_CRITERION = 95
GRADE_MAX_TOKENS_CEILING = 24000


def grade_max_tokens(question: Question) -> int:
    """Output limit for one answer: 4096 for an ordinary rubric, more for a long checklist (256 per criterion beyond 16), capped."""
    extra = max(0, len(question.criteria) - BASE_CRITERIA)
    return min(GRADE_MAX_TOKENS_CEILING, GRADE_MAX_TOKENS + TOKENS_PER_CRITERION * extra)


def expected_grade_tokens(question: Question) -> int:
    """Typical output size for one answer (whole-run estimates)."""
    extra = max(0, len(question.criteria) - BASE_CRITERIA)
    return min(grade_max_tokens(question), EXPECTED_GRADE_OUTPUT_TOKENS + EXPECTED_TOKENS_PER_CRITERION * extra)


class ClaudeGrader:
    name = "claude"

    def __init__(self, llm: StructuredLLM, *, allow_draft: bool = False, retry_delay: float = 1.0,
                 purpose: str = "grade-claude", anchor_cfg: AnchorConfig | None = None):
        self.llm, self.allow_draft, self.retry_delay, self.purpose = llm, allow_draft, retry_delay, purpose
        self.anchor_cfg = anchor_cfg or AnchorConfig()

    @property
    def model(self) -> str:
        return self.llm.model

    def with_model(self, model: str) -> "ClaudeGrader":
        return ClaudeGrader(self.llm.with_model(model), allow_draft=self.allow_draft, retry_delay=self.retry_delay,
                            purpose=self.purpose, anchor_cfg=self.anchor_cfg)

    def chosen_anchors(self, question: Question, anchors: list[GradedAnchor] | None) -> list[GradedAnchor]:
        """The anchors this grader shows for `question` (essay_grader.anchors.select_anchors; [] when none are given)."""
        return select_anchors(question, anchors, self.anchor_cfg).chosen if anchors else []

    def _prompts(self, rubric: Rubric, question: Question, exam_text: str, answer_text: str,
                 anchors: list[GradedAnchor] | None = None) -> tuple[str, str]:
        chosen = self.chosen_anchors(question, anchors)
        if not chosen:   # the prompt is exactly what it was before graded examples existed (tested byte for byte)
            prefix = GRADER_SYSTEM.format(exam=neutralize(exam_text), question_id=question.id, rubric=render_question(rubric, question))
            return prefix, GRADER_USER.format(answer=neutralize(answer_text))
        # with graded examples every untrusted text is also defused against the examples' own tags (no faked or closed example block)
        prefix = GRADER_SYSTEM.format(exam=neutralize(exam_text, ANCHOR_TAGS), question_id=question.id,
                                      rubric=neutralize(render_question(rubric, question), ANCHOR_TAGS))
        return prefix + render_claude(question, chosen), GRADER_USER.format(answer=neutralize(answer_text, ANCHOR_TAGS))

    def estimate_cost(self, rubric: Rubric, question: Question, exam_text: str, answer_text: str, *,
                      worst_case: bool = False, anchors: list[GradedAnchor] | None = None) -> float:
        """USD for one answer: input chars/4 plus typical (or, if worst_case, max) output tokens."""
        prefix, user = self._prompts(rubric, question, exam_text, answer_text, anchors)
        return estimate_cost(self.model, len(prefix) + len(user),
                             grade_max_tokens(question) if worst_case else expected_grade_tokens(question))

    async def grade(self, rubric: Rubric, question: Question, exam_text: str, answer_text: str, *,
                    budget=None, anchors: list[GradedAnchor] | None = None) -> GraderResult:
        if not self.allow_draft:
            rubric.require_locked()
        prefix, user = self._prompts(rubric, question, exam_text, answer_text, anchors)
        hint = {"kind": "grade", "question": question.model_dump(), "answer": answer_text}
        chosen = self.chosen_anchors(question, anchors)
        if chosen:   # offline fakes read them; a real client ignores the hint
            hint["anchors"] = [a.model_dump() for a in chosen]

        async def once() -> GraderResult:
            # BudgetExceeded propagates to the caller (pipeline stops cleanly); it is not a grader error.
            res = await self.llm.call(prefix=prefix, user=user, schema=GradeOutput, max_tokens=grade_max_tokens(question),
                                      effort="high", purpose=self.purpose, budget=budget, hint=hint)
            if not res.ok:  # e.g. refusal: structured error, never a made-up grade
                return GraderResult(grader=self.name, model=self.model, served_model=res.served_model,
                                    question_id=question.id, usage=res.usage.to_dict(), error=res.error)
            out: GradeOutput = res.parsed  # type: ignore[assignment]
            return GraderResult(grader=self.name, model=self.model, served_model=res.served_model,
                                question_id=question.id, grades=self._convert(question, out, answer_text),
                                usage=res.usage.to_dict())

        # A truncated reply is not retried here either: the same prompt hits the same max_tokens and bills again.
        return await with_retries(once, attempts=2, base_delay=self.retry_delay, retry_on=(ValueError, KeyError),
                                  no_retry=(ResponseTruncated,))

    @staticmethod
    def _convert(question: Question, out: GradeOutput, answer_text: str) -> list[CriterionGrade]:
        by_id = {c.id: c for c in question.criteria}
        got = [j.criterion_id for j in out.judgments]
        if sorted(got) != sorted(by_id):
            raise ValueError(f"criterion ids mismatch: expected {sorted(by_id)}, got {sorted(got)}")
        grades = []
        for j in out.judgments:
            c = by_id[j.criterion_id]
            pts = c.points_for(met=j.met, level=j.level, score=j.score)
            label = ("met" if j.met else "not_met") if c.kind == "binary" else j.level if c.kind == "choice" else None
            grades.append(CriterionGrade(
                criterion_id=c.id, points=pts, label=label, score=j.score if c.kind == "score" else None,
                evidence=j.evidence, rationale=j.rationale, confidence=j.confidence,
                invalid_quotes=validate_quotes(answer_text, j.evidence)))
        return grades
