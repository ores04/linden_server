from __future__ import annotations

from dataclasses import dataclass

from pydantic_evals.evaluators import EvaluationReason, Evaluator, EvaluatorContext, LLMJudge

from eval.models import CaseMetadata, FoodLogInput, FoodLogOutput


@dataclass
class MacroAccuracyEvaluator(Evaluator[FoodLogInput, FoodLogOutput, CaseMetadata]):
    """Score 0.0–1.0 based on how close predicted macros are to ground truth.

    Each macro contributes 0.25 to the total score. A macro is within tolerance if the
    absolute error is <= the tolerance for that macro. Linear decay for excess.
    """

    def evaluate(
        self, ctx: EvaluatorContext[FoodLogInput, FoodLogOutput, CaseMetadata]
    ) -> dict[str, EvaluationReason | float]:
        if ctx.metadata is None:
            return {"macro_accuracy": EvaluationReason(value=0.0, reason="no metadata")}

        gt = ctx.metadata.ground_truth
        tol = ctx.metadata.tolerance
        out = ctx.output

        def _macro_score(predicted: float, expected: float, tolerance: float) -> float:
            err = abs(predicted - expected)
            if err <= tolerance:
                return 1.0
            # Decay to 0 at 3x the tolerance
            return max(0.0, 1.0 - (err - tolerance) / (2.0 * tolerance))

        kcal_score = _macro_score(out.kcal, gt.kcal, tol.kcal)
        carbs_score = _macro_score(out.carbs_g, gt.carbs_g, tol.carbs_g)
        fat_score = _macro_score(out.fat_g, gt.fat_g, tol.fat_g)
        protein_score = _macro_score(out.protein_g, gt.protein_g, tol.protein_g)

        overall = (kcal_score + carbs_score + fat_score + protein_score) / 4.0

        return {
            "macro_accuracy": overall,
            "kcal_score": kcal_score,
            "carbs_score": carbs_score,
            "fat_score": fat_score,
            "protein_score": protein_score,
        }


@dataclass
class RoutingEvaluator(Evaluator[FoodLogInput, FoodLogOutput, CaseMetadata]):
    """Score 1.0 if route_used matches expected_route, 0.0 otherwise.

    For category F (mixed meals) both determine_agent and search_agent are accepted.
    """

    def evaluate(
        self, ctx: EvaluatorContext[FoodLogInput, FoodLogOutput, CaseMetadata]
    ) -> EvaluationReason:
        if ctx.metadata is None:
            return EvaluationReason(value=0.0, reason="no metadata")

        actual = ctx.output.route_used
        expected = ctx.metadata.expected_route

        if ctx.metadata.category == "F":
            accepted = {"determine_agent", "search_agent"}
            if actual in accepted:
                return EvaluationReason(value=1.0, reason=f"category F: {actual!r} is acceptable")
            return EvaluationReason(
                value=0.0,
                reason=f"category F: expected determine_agent or search_agent, got {actual!r}",
            )

        if actual == expected:
            return EvaluationReason(value=1.0, reason=f"correct route: {actual!r}")
        return EvaluationReason(
            value=0.0,
            reason=f"expected {expected!r}, got {actual!r}",
        )


# @dataclass
# class PortionInferenceEvaluator(Evaluator[FoodLogInput, FoodLogOutput, CaseMetadata]):
#     """Score how reasonable portion_assumptions are against German DGE reference portions.
#
#     Uses LLMJudge internally with a DGE-aware rubric. Only meaningful when the input
#     did not specify an explicit quantity.
#     """
#
#     model: str = "openrouter:google/gemini-2.0-flash-001"
#
#     async def evaluate(
#         self, ctx: EvaluatorContext[FoodLogInput, FoodLogOutput, CaseMetadata]
#     ) -> dict[str, float | EvaluationReason]:
#         if not ctx.output.portion_assumptions:
#             return {
#                 "portion_inference": EvaluationReason(
#                     value=1.0, reason="no portion assumptions needed"
#                 )
#             }
#
#         rubric = (
#             "Die Portionsannahmen im Feld 'portion_assumptions' sollen den DGE-Referenzwerten "
#             "(Deutsche Gesellschaft für Ernährung) oder üblichen Restaurantportionen in Deutschland entsprechen. "
#             "Bewerte:\n"
#             "1. Sind die angenommenen Mengen realistisch für eine Mahlzeit in Deutschland?\n"
#             "2. Stimmen die Mengen ungefähr mit den DGE-Portionsempfehlungen überein "
#             "(z.B. Fleisch 150g, Gemüse 200g, Beilagen 200-250g)?\n"
#             "3. Sind keine offensichtlich falschen Mengen vorhanden (z.B. 1kg Fleisch für eine Portion)?\n"
#             "Vergib score=1.0 wenn alle Annahmen plausibel sind, 0.5 bei kleinen Abweichungen, "
#             "0.0 bei unrealistischen Mengen."
#         )
#
#         judge = LLMJudge(
#             rubric=rubric,
#             model=self.model,
#             include_input=True,
#             score={"evaluation_name": "portion_score", "include_reason": True},
#             assertion=False,
#         )
#         result = await judge.evaluate(ctx)
#
#         if isinstance(result, dict):
#             return {"portion_inference": result.get("portion_score", 0.0)}
#         return {"portion_inference": result}
