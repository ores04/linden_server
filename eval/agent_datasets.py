from __future__ import annotations

from pathlib import Path

import yaml
from pydantic import ValidationError
from pydantic_evals import Case, Dataset

from eval.agent_evaluators import ExpectedOutcomeJudge, RequiredFieldsEvaluator
from eval.agent_models import AgentEvalInput, AgentEvalMetadata, AgentEvalOutput, AgentEvalStage

_DATA_PATH = Path(__file__).parent / "data" / "agent_cases.yaml"


def _load_raw_cases(path: Path = _DATA_PATH) -> list[dict]:
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    if data is None:
        return []
    if isinstance(data, dict):
        cases = data.get("cases") or []
    elif isinstance(data, list):
        cases = data
    else:
        raise ValueError(f"Unsupported YAML shape in {path.name}: {type(data).__name__}")

    if not isinstance(cases, list):
        raise ValueError(f"Invalid 'cases' format in {path.name}: expected a list")
    return cases


def build_agent_dataset(
    stage: AgentEvalStage | str | None = None,
) -> Dataset[AgentEvalInput, AgentEvalOutput, AgentEvalMetadata]:
    cases: list[Case[AgentEvalInput, AgentEvalOutput, AgentEvalMetadata]] = []
    for index, raw_case in enumerate(_load_raw_cases()):
        name = raw_case.get("name") or f"agent_case_{index}"
        try:
            inputs = AgentEvalInput.model_validate(raw_case["inputs"])
        except (ValidationError, KeyError) as exc:
            raise ValueError(f"Case {name!r}: invalid inputs - {exc}") from exc

        if stage is not None and inputs.stage != stage:
            continue

        try:
            metadata = AgentEvalMetadata.model_validate(raw_case["metadata"])
        except (ValidationError, KeyError) as exc:
            raise ValueError(f"Case {name!r}: invalid metadata - {exc}") from exc

        cases.append(
            Case(
                name=name,
                inputs=inputs,
                expected_output=None,
                metadata=metadata,
            )
        )

    return Dataset(
        name="v2_process_note_agent_flow",
        cases=cases,
        evaluators=[RequiredFieldsEvaluator(), ExpectedOutcomeJudge()],
    )
