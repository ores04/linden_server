"""
Screen Analyzer — calls OpenRouter with a vision model,
parses the ScreenAnalysis JSON, and renders bounding boxes + element info.

Usage:
    pip install requests pillow
    python analyze_screen.py

Set your OpenRouter API key and image path below.
"""

import asyncio
import base64
import json
import os
import re
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont
from dotenv import load_dotenv

from openrouter import router_client, GEMINI_FLASH_LITE, JSON_FORMAT

# ─── CONFIG ──────────────────────────────────────────────────────────────────
load_dotenv()
IMAGE_PATH   = "Simulator Screenshot - iPhone 17 Pro - 2026-05-07 at 21.27.57.png"          # ← change to your screenshot path

# Using Gemini Flash Lite from openrouter.py
GEMINI_PRO = "google/gemini-3.1-pro-preview"

MODEL = GEMINI_PRO

OUTPUT_PATH  = "annotated_output.png"    # rendered output image

# ─── SYSTEM PROMPT ───────────────────────────────────────────────────────────

SYSTEM_PROMPT = """You are a UI analysis expert. Your task is to analyze a mobile or web application screenshot and extract structured information about the screen's content, layout, and interactive elements.

Analyze the provided screenshot carefully and return a single JSON object conforming to the ScreenAnalysis schema. Do not include any text outside the JSON object.

Follow these rules:

SCREEN IDENTIFICATION
- Assign a short, descriptive snake_case screen_id (e.g. "home_feed", "settings_main", "checkout_address")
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
- A potential_edge_description when the interaction likely causes a meaningful app outcome that should be tracked as a potential graph edge. Include navigation to another screen/tab, opening a modal/picker/detail view, refreshing or reloading content, submitting/creating/deleting data, starting capture/input, or launching an external destination. Use a concise human-readable outcome such as "Settings", "Notifications", "Voice input", "Water tab", "Food entry details", or "Refreshes journal feed". Use null for non-interactive decoration and for controls that only change a purely local visual state.

LAYOUT & SCROLL
- Identify fixed zones: header, footer, bottom_nav, fab, status_bar
- Set is_scrollable to true if the screen has scrollable content
- Set has_content_below_fold and has_content_above_fold accordingly

POTENTIAL EDGES
- Return a top-level potential_edges array for likely interaction outcomes. Include taps on elements and screen-level gestures.
- Each potential edge should include from_element_id (matching an element_id, or null for a screen-level gesture), trigger (tap, swipe_left, swipe_right, pull_to_refresh, long_press, etc.), and potential_edge_description.
- Use potential_edge_description for the user-visible outcome, not just the mechanics. For example: "Settings", "Notifications", "Food entry details", "Refreshes journal feed", or "Starts voice input".
- Also copy the same potential_edge_description onto the related element when from_element_id is not null.

POSSIBLE GESTURES
- List gestures beyond taps: swipe_left, swipe_right, pull_to_refresh, pinch_zoom, long_press, double_tap

OUTPUT FORMAT
Return only valid JSON. No markdown, no explanation, no preamble, no ```json fences."""

# ─── COLOUR MAP BY ELEMENT TYPE ──────────────────────────────────────────────

TYPE_COLORS = {
    "button":          "#4A90D9",
    "icon_button":     "#7B68EE",
    "fab":             "#FF6B6B",
    "text_link":       "#20B2AA",
    "input_text":      "#FFA500",
    "input_search":    "#FFD700",
    "input_select":    "#FF8C00",
    "input_toggle":    "#32CD32",
    "input_checkbox":  "#3CB371",
    "input_radio":     "#2E8B57",
    "card":            "#87CEEB",
    "list_item":       "#B0C4DE",
    "tab":             "#DDA0DD",
    "bottom_nav_item": "#DB7093",
    "top_nav_item":    "#CD853F",
    "menu_item":       "#BC8F8F",
    "avatar":          "#F0E68C",
    "chip":            "#E0E0E0",
    "swipeable":       "#98FB98",
    "scrollable_area": "#F5F5DC",
    "other":           "#D3D3D3",
}

DEFAULT_COLOR = "#AAAAAA"

# ─── HELPERS ─────────────────────────────────────────────────────────────────

def call_openrouter(image_path: str) -> dict:
    """Send the image to OpenRouter and return the parsed ScreenAnalysis dict."""

    async def _call():
        # Read and encode the image
        with open(image_path, "rb") as f:
            image_data = base64.standard_b64encode(f.read()).decode("utf-8")

        # Determine media type
        ext = Path(image_path).suffix.lower()
        media_type_map = {
            ".jpg":  "image/jpeg",
            ".jpeg": "image/jpeg",
            ".png":  "image/png",
            ".webp": "image/webp",
            ".gif":  "image/gif",
        }
        media_type = media_type_map.get(ext, "image/png")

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

        # Strip markdown fences and other common wrappers (in case model ignores instructions)
        raw = re.sub(r"^```(?:json)?\s*", "", raw, flags=re.MULTILINE)
        raw = re.sub(r"\s*```$", "", raw, flags=re.MULTILINE)
        raw = raw.strip()

        # Try to extract JSON if it's wrapped in text
        if not raw.startswith("{"):
            start = raw.find("{")
            end = raw.rfind("}")
            if start != -1 and end != -1 and end > start:
                raw = raw[start:end+1]

        try:
            return json.loads(raw)
        except json.JSONDecodeError as e:
            print(f"\n❌  Failed to parse JSON response from OpenRouter")
            print(f"    Error: {e}")
            print(f"    Raw response (first 500 chars):\n{raw[:500]}")
            raise

    return asyncio.run(_call())


def get_font(size: int):
    """Try to load a TrueType font, fall back to default."""
    try:
        return ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", size)
    except Exception:
        return ImageFont.load_default()


def render_analysis(image_path: str, analysis: dict, output_path: str):
    """Draw bounding boxes and labels onto the image and save it."""
    img   = Image.open(image_path).convert("RGBA")
    overlay = Image.new("RGBA", img.size, (0, 0, 0, 0))
    draw  = ImageDraw.Draw(overlay)

    label_font  = get_font(11)
    header_font = get_font(14)

    elements = analysis.get("elements", [])

    for el in elements:
        bbox = el.get("bbox") or el.get("bounds") or el.get("bounding_box") or {}
        raw_x = bbox.get("x")
        raw_y = bbox.get("y")
        raw_w = bbox.get("width")
        raw_h = bbox.get("height")

        if raw_w is None or raw_h is None or raw_w <= 0 or raw_h <= 0:
            continue

        # Scale from normalized 0-1000 coordinates to actual image pixel size
        x = (raw_x / 1000.0) * img.width
        y = (raw_y / 1000.0) * img.height
        w = (raw_w / 1000.0) * img.width
        h = (raw_h / 1000.0) * img.height

        el_type = el.get("type", "other")
        hex_color = TYPE_COLORS.get(el_type, DEFAULT_COLOR)

        # Convert hex → RGBA
        r = int(hex_color[1:3], 16)
        g = int(hex_color[3:5], 16)
        b = int(hex_color[5:7], 16)

        # Filled semi-transparent rect
        draw.rectangle([x, y, x + w, y + h], fill=(r, g, b, 50))
        # Border (primary = thicker)
        border = 3 if el.get("is_primary") else 2
        draw.rectangle([x, y, x + w, y + h], outline=(r, g, b, 220), width=border)

        # Label text
        label_text = el.get("label") or el.get("icon_description") or el_type
        tag = f"[{el_type}] {label_text}"

        # Label pill background
        bbox_text = draw.textbbox((0, 0), tag, font=label_font)
        tw = bbox_text[2] - bbox_text[0]
        th = bbox_text[3] - bbox_text[1]
        pad = 3
        lx = x
        ly = max(0, y - th - pad * 2 - 2)
        draw.rectangle([lx, ly, lx + tw + pad * 2, ly + th + pad * 2],
                       fill=(r, g, b, 200))
        draw.text((lx + pad, ly + pad), tag, font=label_font, fill=(255, 255, 255, 255))

    # Merge overlay
    img = Image.alpha_composite(img, overlay).convert("RGB")
    draw_final = ImageDraw.Draw(img)

    # ── Summary panel at bottom ──────────────────────────────────────────────
    panel_h = 28 + len(elements) * 18 + 80
    panel = Image.new("RGB", (img.width, panel_h), (30, 30, 30))
    pd = ImageDraw.Draw(panel)

    screen_label = analysis.get("label", "Unknown Screen")
    screen_type  = analysis.get("screen_type", "")
    platform     = analysis.get("platform", "")
    confidence   = analysis.get("confidence", "?")
    notes        = analysis.get("analysis_notes", "")

    pd.text((12, 8),  f"Screen: {screen_label}  |  Type: {screen_type}  |  Platform: {platform}  |  Confidence: {confidence}",
            font=header_font, fill=(255, 255, 200))

    y_off = 30
    pd.text((12, y_off), "Elements detected:", font=label_font, fill=(180, 180, 180))
    y_off += 18

    for el in elements:
        el_id   = el.get("element_id", "?")
        el_type = el.get("type", "?")
        action  = el.get("predicted_action", "")[:80]
        primary = " ★" if el.get("is_primary") else ""
        line = f"  {el_id} [{el_type}]{primary} → {action}"
        pd.text((12, y_off), line, font=label_font, fill=(210, 210, 210))
        y_off += 18

    if notes:
        y_off += 4
        pd.text((12, y_off), f"Notes: {notes}", font=label_font, fill=(160, 160, 140))
        y_off += 18

    # Gesture summary
    gestures = analysis.get("possible_gestures", [])
    if gestures:
        y_off += 4
        # Handle both list of strings and list of dicts (depending on model output)
        if all(isinstance(g, str) for g in gestures):
            g_text = "Gestures: " + ", ".join(gestures)
        else:
            g_text = "Gestures: " + ", ".join(g.get("gesture_type", str(g)) if isinstance(g, dict) else str(g) for g in gestures)
        pd.text((12, y_off), g_text, font=label_font, fill=(150, 200, 150))

    # Stack image + panel
    combined = Image.new("RGB", (img.width, img.height + panel_h))
    combined.paste(img,   (0, 0))
    combined.paste(panel, (0, img.height))
    combined.save(output_path)

    print(f"\n✅  Annotated image saved → {output_path}")


def print_summary(analysis: dict):
    """Print a clean text summary to stdout."""
    print("\n" + "=" * 60)
    print(f"  Screen:     {analysis.get('label')} ({analysis.get('screen_id')})")
    print(f"  Type:       {analysis.get('screen_type')}")
    print(f"  Platform:   {analysis.get('platform')}  |  Theme: {analysis.get('theme')}")
    dims = analysis.get("dimensions", {})
    if dims:
        print(f"  Dimensions: {dims.get('width')}×{dims.get('height')} px")
    print(f"  Scrollable: {analysis.get('is_scrollable')}  |  "
          f"Content below fold: {analysis.get('has_content_below_fold')}")
    print(f"  Confidence: {analysis.get('confidence')}")
    print("=" * 60)

    elements = analysis.get("elements", [])
    print(f"\n  {len(elements)} elements detected:\n")
    for el in elements:
        primary = " ★ PRIMARY" if el.get("is_primary") else ""
        active  = " [ACTIVE]"  if el.get("is_active")  else ""
        bbox    = el.get("bbox") or el.get("bounds") or el.get("bounding_box") or {}
        print(f"  [{el.get('type')}] {el.get('element_id')}{primary}{active}")
        print(f"    Label:  {el.get('label') or '(none)'}")
        print(f"    BBox:   x={bbox.get('x', '?')} y={bbox.get('y', '?')} "
              f"w={bbox.get('width', '?')} h={bbox.get('height', '?')}")
        print(f"    Action: {el.get('predicted_action')}")
        if el.get("leads_to_screen_description"):
            print(f"    Leads → {el.get('leads_to_screen_description')}")
        print()

    gestures = analysis.get("possible_gestures", [])
    if gestures:
        print("  Possible gestures:")
        for g in gestures:
            if isinstance(g, dict):
                print(f"    {g.get('gesture_type', '?')} on {g.get('target_description', '?')}")
                if "predicted_result" in g:
                    print(f"    → {g['predicted_result']}")
            else:
                print(f"    {str(g)}")
        print()

    notes = analysis.get("analysis_notes")
    if notes:
        print(f"  Notes: {notes}\n")


# ─── MAIN ─────────────────────────────────────────────────────────────────────

def main():
    # Allow overriding image path from CLI arg
    image_path = sys.argv[1] if len(sys.argv) > 1 else IMAGE_PATH

    if not Path(image_path).exists():
        print(f"❌  Image not found: {image_path}")
        print("    Set IMAGE_PATH in the script or pass the path as an argument.")
        sys.exit(1)

    print(f"🔍  Analyzing: {image_path}")
    print(f"    Model: {MODEL}")
    print("    Calling OpenRouter API...")

    analysis = call_openrouter(image_path)

    print_summary(analysis)
    render_analysis(image_path, analysis, OUTPUT_PATH)

    # Also save raw JSON
    json_path = OUTPUT_PATH.replace(".png", ".json")
    with open(json_path, "w") as f:
        json.dump(analysis, f, indent=2)
    print(f"📄  Raw JSON saved    → {json_path}")


if __name__ == "__main__":
    main()
