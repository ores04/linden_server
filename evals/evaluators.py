from dataclasses import dataclass

from pydantic_evals.evaluators import Evaluator, EvaluatorContext

from calories.models import FoodNutriResponse, WaterNutriResponse, WorkoutNutriResponse


@dataclass
class TypeCorrect(Evaluator):
    """Pass if output.type == metadata['expected_type']."""

    def evaluate(self, ctx: EvaluatorContext) -> bool:
        return ctx.output.type == ctx.metadata["expected_type"]


@dataclass
class CaloriesInRange(Evaluator):
    """For FoodNutriResponse: pass if cal_range[0] <= calories <= cal_range[1]."""

    def evaluate(self, ctx: EvaluatorContext) -> bool:
        if not isinstance(ctx.output, FoodNutriResponse):
            return True  # skip — TypeCorrect will flag wrong type
        lo, hi = ctx.metadata["cal_range"]
        return lo <= ctx.output.calories <= hi


@dataclass
class WorkoutRangeValid(Evaluator):
    """Pass if kcal_min > 0 and kcal_max >= kcal_min."""

    def evaluate(self, ctx: EvaluatorContext) -> bool:
        if not isinstance(ctx.output, WorkoutNutriResponse):
            return True
        return ctx.output.kcal_min > 0 and ctx.output.kcal_max >= ctx.output.kcal_min


@dataclass
class WorkoutMethodCorrect(Evaluator):
    """Pass if method_used == metadata['expected_method'] (skipped if key absent)."""

    def evaluate(self, ctx: EvaluatorContext) -> bool:
        expected = (ctx.metadata or {}).get("expected_method")
        if expected is None:
            return True
        if not isinstance(ctx.output, WorkoutNutriResponse):
            return False
        return ctx.output.method_used == expected


@dataclass
class HasReasoning(Evaluator):
    """Pass if the output contains a non-empty reasoning / recovery_reasoning field."""

    def evaluate(self, ctx: EvaluatorContext) -> bool:
        o = ctx.output
        if isinstance(o, FoodNutriResponse):
            return bool(o.reasoning)
        if isinstance(o, WorkoutNutriResponse):
            return bool(o.recovery_reasoning)
        if isinstance(o, WaterNutriResponse):
            return bool(o.reasoning)
        return False


@dataclass
class WaterMlInRange(Evaluator):
    """For WaterNutriResponse: pass if ml_range[0] <= amount_ml <= ml_range[1]."""

    def evaluate(self, ctx: EvaluatorContext) -> bool:
        if not isinstance(ctx.output, WaterNutriResponse):
            return True  # skip — TypeCorrect will flag wrong type
        lo, hi = ctx.metadata["ml_range"]
        return lo <= ctx.output.amount_ml <= hi
