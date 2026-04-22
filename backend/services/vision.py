from __future__ import annotations


def default_page_analysis() -> dict:
    # Minimal shape compatible with the SRS analysis contract.
    return {
        "page_identified": "Không xác định",
        "current_url_visible": None,
        # Unknown by default. Vision may set to true/false.
        "step_completed": None,
        "completion_reason": "",
        "target_element": {
            "description": "",
            "visible": False,
            "approximate_bbox": {"x": 0, "y": 0, "width": 0, "height": 0},
            "css_selector_guess": None,
        },
        "page_matches_expected": False,
        "unexpected_elements": [],
        "confidence": "low",
    }
