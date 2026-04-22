from __future__ import annotations

from typing import Literal, Optional, TypedDict


class Milestone(TypedDict):
    milestone_number: int
    total_milestones: int
    title_vi: str
    goal_vi: str
    expected_url_contains: str | None
    action_tier: Literal["inform", "confirm", "handoff"]
    completed: bool


class AgentState(TypedDict):
    session_id: str
    conversation_history: list[dict]
    user_intent: Optional[str]
    procedure_name: Optional[str]
    milestones: list[Milestone]
    current_milestone_index: int
    memory_summary: str
    search_results_raw: Optional[str]
    last_screenshot_b64: Optional[str]
    last_page_analysis: Optional[dict]
    current_url: Optional[str]
    # URL (without query) captured right before asking the user to act.
    action_url: Optional[str]
    login_required: bool
    login_completed: bool
    login_verification_pending: bool
    session_status: Literal[
        "idle",
        "parsing_intent",
        "searching",
        "planning",
        "awaiting_login",
        "executing",
        "awaiting_user",
        "verifying",
        "recovering",
        "complete",
        "error",
    ]
    error_message: Optional[str]
    recovery_attempts: int


def new_state(session_id: str) -> AgentState:
    return {
        "session_id": session_id,
        "conversation_history": [],
        "user_intent": None,
        "procedure_name": None,
        "milestones": [],
        "current_milestone_index": 0,
        "memory_summary": "",
        "search_results_raw": None,
        "last_screenshot_b64": None,
        "last_page_analysis": None,
        "current_url": None,
        "action_url": None,
        "login_required": False,
        "login_completed": False,
        "login_verification_pending": False,
        "session_status": "idle",
        "error_message": None,
        "recovery_attempts": 0,
    }
