from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from pydantic_evals.evaluators import EvaluationReason, Evaluator, EvaluatorContext, LLMJudge

from eval.agent_models import AgentEvalInput, AgentEvalMetadata, AgentEvalOutput

_JUDGE_MODEL = "openrouter:google/gemini-3-flash-preview"


def _path_exists(value: Any, path: str) -> bool:
    current = value
    for part in path.split("."):
        if isinstance(current, dict):
            if part not in current:
                return False
            current = current[part]
            continue

        if isinstance(current, list) and part.isdigit():
            index = int(part)
            if index >= len(current):
                return False
            current = current[index]
            continue

        return False
    return current is not None


@dataclass
class RequiredFieldsEvaluator(Evaluator[AgentEvalInput, AgentEvalOutput, AgentEvalMetadata]):
    """Validate required output paths before the LLM judge scores semantics."""

    def evaluate(
        self,
        ctx: EvaluatorContext[AgentEvalInput, AgentEvalOutput, AgentEvalMetadata],
    ) -> EvaluationReason:
        metadata = ctx.metadata
        if metadata is None:
            return EvaluationReason(value=0.0, reason="no metadata")

        missing = [
            path
            for path in metadata.required_fields
            if not _path_exists(ctx.output.output, path)
        ]
        if missing:
            return EvaluationReason(
                value=0.0,
                reason=f"missing required output fields: {', '.join(missing)}",
            )
        return EvaluationReason(value=1.0, reason="all required output fields present")


@dataclass
class ExpectedOutcomeJudge(Evaluator[AgentEvalInput, AgentEvalOutput, AgentEvalMetadata]):
    """LLM-judge evaluator for stage-specific semantic expectations."""

    model: str = _JUDGE_MODEL

    async def evaluate(
        self,
        ctx: EvaluatorContext[AgentEvalInput, AgentEvalOutput, AgentEvalMetadata],
    ):
        metadata = ctx.metadata
        if metadata is None:
            return {"expected_outcome": EvaluationReason(value=0.0, reason="no metadata")}

        rubric = (
            "You are grading a live eval for a nutrition/workout parsing pipeline stage.\n"
            "Use the case documentation and expected outcome below to score the actual output.\n\n"
            f"Case tests: {metadata.tests}\n"
            f"Expected outcome: {metadata.expected_outcome}\n"
            f"Additional notes: {metadata.notes or 'none'}\n\n"
            "Scoring:\n"
            "- 1.0: the output satisfies all important expectations.\n"
            "- 0.5: the output is mostly correct but misses a non-critical detail.\n"
            "- 0.0: the output has the wrong category, is missing the core object, "
            "or fails a major semantic expectation.\n"
            "Be tolerant of reasonable nutrition/calorie estimate variance, but strict about "
            "routing, flags, units, and whether required concepts are present."
        )
        judge = LLMJudge(
            rubric=rubric,
            model=self.model,
            include_input=True,
            score={"evaluation_name": "expected_outcome", "include_reason": True},
            assertion=False,
        )
        return await judge.evaluate(ctx)
