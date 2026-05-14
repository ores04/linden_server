from cs.jobs.models import ScreenshotImage
from cs.processing.service import _build_screen_records


def _image_data() -> ScreenshotImage:
    return ScreenshotImage(index=0, filename="screen.png", content_type="image/png", data=b"png")


def test_build_screen_records_infers_potential_edges_from_navigation_actions():
    analysis = {
        "id": "journal_feed",
        "label": "Journal Feed",
        "screen_type": "list",
        "elements": [
            {
                "element_id": "icon_settings",
                "type": "icon_button",
                "label": None,
                "predicted_action": "opens_settings",
            },
            {
                "element_id": "fab_microphone",
                "type": "fab",
                "label": None,
                "predicted_action": "opens_voice_input",
            },
            {
                "element_id": "btn_refresh",
                "type": "button",
                "label": "Refresh",
                "predicted_action": "refreshes_journal_feed",
            },
            {
                "element_id": "nav_item_fire",
                "type": "bottom_nav_item",
                "label": None,
                "is_active": True,
                "predicted_action": "navigates_to_fire_tab",
            },
            {
                "element_id": "toggle_sound",
                "type": "input_toggle",
                "label": "Sound",
                "predicted_action": "toggles_sound",
            },
        ],
    }

    screen_row, element_rows, edge_rows = _build_screen_records(
        job_id="job-1",
        project_id="project-1",
        image_data=_image_data(),
        screenshot_url="https://example.com/screen.png",
        analysis=analysis,
    )

    assert screen_row["screen_id"] == "journal_feed"
    assert [row["leads_to_description"] for row in element_rows] == [
        "Settings",
        "Voice input",
        "Refreshes journal feed",
        None,
        None,
    ]
    assert [
        (row["from_element_id"], row["predicted_destination"]) for row in edge_rows
    ] == [
        ("icon_settings", "Settings"),
        ("fab_microphone", "Voice input"),
        ("btn_refresh", "Refreshes journal feed"),
    ]


def test_build_screen_records_prefers_explicit_leads_to_description():
    analysis = {
        "screen_id": "journal_feed",
        "label": "Journal Feed",
        "elements": [
            {
                "element_id": "list_item_schnitzel",
                "type": "list_item",
                "label": "Schnitzel",
                "predicted_action": "opens_item_details",
                "potential_edge_description": "Food entry detail",
            }
        ],
    }

    _, element_rows, edge_rows = _build_screen_records(
        job_id="job-1",
        project_id="project-1",
        image_data=_image_data(),
        screenshot_url="https://example.com/screen.png",
        analysis=analysis,
    )

    assert element_rows[0]["leads_to_description"] == "Food entry detail"
    assert edge_rows[0]["predicted_destination"] == "Food entry detail"


def test_build_screen_records_deduplicates_same_destination_edges():
    analysis = {
        "screen_id": "journal_feed",
        "label": "Journal Feed",
        "elements": [
            {
                "element_id": "list_item_schnitzel",
                "type": "list_item",
                "label": "Schnitzel",
                "predicted_action": "opens_item_details",
            },
            {
                "element_id": "list_item_pizza",
                "type": "list_item",
                "label": "Pizza",
                "predicted_action": "opens_item_details",
            },
        ],
    }

    _, element_rows, edge_rows = _build_screen_records(
        job_id="job-1",
        project_id="project-1",
        image_data=_image_data(),
        screenshot_url="https://example.com/screen.png",
        analysis=analysis,
    )

    assert [row["leads_to_description"] for row in element_rows] == [
        "Item details",
        "Item details",
    ]
    assert [
        (row["from_element_id"], row["predicted_destination"]) for row in edge_rows
    ] == [
        ("list_item_schnitzel", "Item details"),
    ]


def test_build_screen_records_adds_screen_level_potential_edges():
    analysis = {
        "screen_id": "journal_feed",
        "label": "Journal Feed",
        "elements": [],
        "potential_edges": [
            {
                "from_element_id": None,
                "trigger": "pull_to_refresh",
                "potential_edge_description": "Refreshes journal feed",
            }
        ],
        "possible_gestures": ["pull_to_refresh"],
    }

    _, _, edge_rows = _build_screen_records(
        job_id="job-1",
        project_id="project-1",
        image_data=_image_data(),
        screenshot_url="https://example.com/screen.png",
        analysis=analysis,
    )

    assert [
        (row["from_element_id"], row["predicted_destination"]) for row in edge_rows
    ] == [
        (None, "Refreshes journal feed"),
    ]


def test_build_screen_records_infers_legacy_pull_to_refresh_gesture_edge():
    analysis = {
        "screen_id": "journal_feed",
        "label": "Journal Feed",
        "elements": [],
        "possible_gestures": ["pull_to_refresh"],
    }

    _, _, edge_rows = _build_screen_records(
        job_id="job-1",
        project_id="project-1",
        image_data=_image_data(),
        screenshot_url="https://example.com/screen.png",
        analysis=analysis,
    )

    assert [
        (row["from_element_id"], row["predicted_destination"]) for row in edge_rows
    ] == [
        (None, "Refreshes current screen"),
    ]
