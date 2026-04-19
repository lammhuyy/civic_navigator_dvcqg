from __future__ import annotations

from typing import Literal, Optional, TypedDict


class ProcedureStep(TypedDict):
    step_number: int
    total_steps: int
    label_vi: str
    expected_url_pattern: str
    action_tier: Literal["inform", "confirm", "handoff"]
    instruction_vi: str
    field_name: Optional[str]
    is_personal_data: bool
    completed: bool


class AgentState(TypedDict):
    session_id: str
    conversation_history: list[dict]
    user_intent: Optional[str]
    procedure_name: Optional[str]
    procedure_steps: list[ProcedureStep]
    current_step_index: int
    search_results_raw: Optional[str]
    last_screenshot_b64: Optional[str]
    last_page_analysis: Optional[dict]
    current_url: Optional[str]
    login_required: bool
    login_completed: bool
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
        "procedure_steps": [],
        "current_step_index": 0,
        "search_results_raw": None,
        "last_screenshot_b64": None,
        "last_page_analysis": None,
        "current_url": None,
        "login_required": False,
        "login_completed": False,
        "session_status": "idle",
        "error_message": None,
        "recovery_attempts": 0,
    }
