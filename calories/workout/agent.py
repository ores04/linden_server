import json

from fastapi import HTTPException

from calories.models import WorkoutNutriResponse
from calories.prompts import build_workout_agent_prompt
from calories.workout.models import WorkoutAgentFinalResponse
from calories.workout.tools import ALL_TOOLS, TOOL_REGISTRY
from log_events import ToolInvocationEvent, ToolResultEvent, WorkoutAgentTurnEvent, emit
from openrouter import GEMINI_FLASH_LITE, router_client

_MAX_TURNS = 5


async def run_workout_agent(text: str, weight_kg: float | None) -> WorkoutNutriResponse:
    """
    Agentic loop: calls Gemini Flash Lite with exercise tools until it produces
    a final JSON answer or the turn limit is reached.
    """
    messages = build_workout_agent_prompt(text, weight_kg)
    tools_used: list[str] = []

    for turn in range(_MAX_TURNS):
        completion = await router_client.chat_raw(
            model=GEMINI_FLASH_LITE,
            messages=messages,
            tools=ALL_TOOLS,
        )
        choice = completion.choices[0]
        emit(WorkoutAgentTurnEvent(turn=turn, finish_reason=choice.finish_reason or ""))

        if choice.finish_reason == "tool_calls":
            messages.append(choice.message.model_dump(exclude_none=True))

            for tc in choice.message.tool_calls or []:
                tool_name = tc.function.name
                args: dict = json.loads(tc.function.arguments)

                # Inject user weight if the tool accepts it and the caller didn't supply it
                if weight_kg is not None and "weight_kg" not in args:
                    args["weight_kg"] = weight_kg

                emit(ToolInvocationEvent(tool_name=tool_name, args=args))

                if tool_name not in TOOL_REGISTRY:
                    raise HTTPException(502, f"Workout agent requested unknown tool: {tool_name}")

                result = TOOL_REGISTRY[tool_name](**args)
                emit(ToolResultEvent(tool_name=tool_name, result=result))
                tools_used.append(tool_name)

                messages.append({
                    "role": "tool",
                    "tool_call_id": tc.id,
                    "content": json.dumps(result),
                })

        elif choice.finish_reason == "stop":
            parsed = WorkoutAgentFinalResponse.model_validate_json(
                choice.message.content or ""
            )
            return WorkoutNutriResponse(
                **parsed.model_dump(),
                tools_used=tools_used,
            )

        else:
            raise HTTPException(
                502,
                f"Unexpected finish_reason from workout agent: {choice.finish_reason!r}",
            )

    raise HTTPException(502, "Workout agent exceeded maximum turns without a final answer")
