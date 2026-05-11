import base64
import json
import re
from typing import Any

from cs.openrouter_client import router_client
from openrouter import JSON_FORMAT

GEMINI_PRO = "google/gemini-3.1-pro-preview"
MODEL = GEMINI_PRO

SYSTEM_PROMPT = """You are a UI analysis expert. Your task is to analyze a mobile or web application screenshot and extract structured information about the screen's content, layout, and interactive elements.

Analyze the provided screenshot carefully and return a single JSON object conforming to the ScreenAnalysis schema. Do not include any text outside the JSON object.

Follow these rules:

SCREEN IDENTIFICATION
- Assign a short, descriptive snake_case id (e.g. "home_feed", "settings_main", "checkout_address")
- Give a human-readable label (e.g. "Home Feed", "Settings", "Checkout – Address")
- Identify the screen type from: home, list, detail, form, modal, dialog, onboarding, auth, settings, navigation, empty_state, error, loading, other

ELEMENT DETECTION
For every visible interactive element, extract:
- A unique snake_case element_id scoped to this screen (e.g. "btn_submit", "input_email")
- The element type: button, icon_button, text_link, input_text, input_search, input_select, input_toggle, input_checkbox, input_radio, image, card, list_item, tab, bottom_nav_item, top_nav_item, menu_item, fab, avatar, chip, swipeable, scrollable_area, other
- The visible label text (null if icon-only)
- Bounding box as {x, y, width, height}. CRITICAL: You MUST use normalized 0-1000 coordinates (where 0,0 is top-left and 1000,1000 is bottom-right). Example: full width is 1000.
- Whether it is currently active/selected (is_active)
- An is_primary flag for the most prominent CTA on the screen (only one element should be true)
- A predicted_action: what happens when the user interacts with this element

LAYOUT & SCROLL
- Identify fixed zones: header, footer, bottom_nav, fab, status_bar
- Set is_scrollable to true if the screen has scrollable content
- Set has_content_below_fold and has_content_above_fold accordingly

POSSIBLE GESTURES
- List gestures beyond taps: swipe_left, swipe_right, pull_to_refresh, pinch_zoom, long_press, double_tap

OUTPUT FORMAT
Return only valid JSON. No markdown, no explanation, no preamble, no ```json fences."""


async def analyze_screenshot(image_bytes: bytes, content_type: str) -> dict[str, Any]:
    """Send screenshot bytes to OpenRouter and return parsed ScreenAnalysis JSON."""
    image_data = base64.standard_b64encode(image_bytes).decode("utf-8")
    media_type = _normalize_content_type(content_type)

    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {
            "role": "user",
            "content": [
                {
                    "type": "image_url",
                    "image_url": {
                        "url": f"data:{media_type};base64,{image_data}"
                    },
                },
                {
                    "type": "text",
                    "text": "Analyze this screenshot and return the ScreenAnalysis JSON. Return only the JSON object, no markdown code fences.",
                },
            ],
        },
    ]

    raw = await router_client.chat(MODEL, messages, response_format=JSON_FORMAT)
    return _parse_json_object(raw)


def _normalize_content_type(content_type: str | None) -> str:
    if content_type and content_type.startswith("image/"):
        return content_type
    return "image/png"


def _parse_json_object(raw: str) -> dict[str, Any]:
    raw = re.sub(r"^```(?:json)?\s*", "", raw, flags=re.MULTILINE)
    raw = re.sub(r"\s*```$", "", raw, flags=re.MULTILINE)
    raw = raw.strip()

    if not raw.startswith("{"):
        start = raw.find("{")
        end = raw.rfind("}")
        if start != -1 and end != -1 and end > start:
            raw = raw[start:end + 1]

    parsed = json.loads(raw)
    if not isinstance(parsed, dict):
        raise ValueError("ScreenAnalysis response must be a JSON object.")
    return parsed
