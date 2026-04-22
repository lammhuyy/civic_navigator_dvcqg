from __future__ import annotations

from typing import Literal, TypedDict

from backend.agent.state import AgentState, Milestone


class CurrentContext(TypedDict):
    mode: Literal["milestone"]
    index: int
    total: int
    title_vi: str
    instruction_vi: str
    action_tier: Literal["inform", "confirm", "handoff"]
    expected_url_substring: str


def get_current_context(state: AgentState) -> CurrentContext | None:
    """Return the current unit of work.

    In the refactor, milestones are the primary unit. Legacy steps remain for
    fallback/compat.
    """

    ms: list[Milestone] = state.get("milestones") or []
    if not ms:
        return None
    idx = int(state.get("current_milestone_index") or 0)
    if idx < 0 or idx >= len(ms):
        return None
    m = ms[idx]
    return {
        "mode": "milestone",
        "index": idx,
        "total": len(ms) or 1,
        "title_vi": str(m.get("title_vi") or f"Chặng {idx + 1}"),
        "instruction_vi": str(m.get("goal_vi") or ""),
        "action_tier": (m.get("action_tier") or "inform"),
        "expected_url_substring": str(m.get("expected_url_contains") or ""),
    }


def expected_url_matches(expected_substring: str, url: str | None) -> bool:
    if not expected_substring or not url:
        return False
    return expected_substring.lower() in url.lower()


def is_login_context(title_vi: str, url: str | None) -> bool:
    t = (title_vi or "").lower()
    u = (url or "").lower()
    if any(k in t for k in ["đăng nhập", "dang nhap"]):
        return True
    if any(k in u for k in ["dang-nhap", "login", "sso"]):
        return True
    return False


def evaluate_completion(
    *,
    action_tier: str,
    expected_ok: bool,
    step_completed: bool | None,
    url_before_action: str | None,
    current_url: str | None,
    unexpected_elements: list[str] | None,
) -> tuple[bool, str]:
    """Return (ok, reason).

    Policy (MVP):
    - confirm/handoff: prefer explicit step_completed from vision.
      fallback to navigation change (URL changed) if we also match expected.
    - inform: allow expected_ok (navigation/read-only milestone).
    """

    unexpected = unexpected_elements or []
    if unexpected:
        return False, "unexpected_elements"

    tier = (action_tier or "inform").lower()
    if isinstance(step_completed, bool) and step_completed:
        return True, "step_completed"

    url_changed = bool(url_before_action and current_url and url_before_action != current_url)

    if tier == "inform":
        if expected_ok:
            return True, "expected_url"
        if url_changed:
            return True, "url_changed"
        return False, "not_enough_signal"

    # confirm/handoff
    if expected_ok and url_changed:
        return True, "expected_url_and_changed"
    return False, "not_completed"


class Decision(TypedDict, total=False):
    kind: Literal[
        "request_screenshot",
        "start_login_handoff",
        "start_data_handoff",
        "show_instruction",
        "advance",
        "recover",
        "complete",
    ]
    text_vi: str
    field_description: str


def decide_next_action(state: AgentState) -> Decision:
    """Pure decision helper.

    Runner remains responsible for IO (WS messages, overlay injection, vision call).
    This function decides which *mode* the runner should enter next.
    """

    ctx = get_current_context(state)
    if not ctx:
        return {"kind": "complete"}

    # Login is always a hard handoff.
    if is_login_context(ctx["title_vi"], state.get("current_url")) and not state.get("login_completed"):
        return {"kind": "start_login_handoff"}

    if ctx["action_tier"] == "handoff":
        return {
            "kind": "start_data_handoff",
            "field_description": ctx["title_vi"],
            "text_vi": "Chặng này cần bạn tự nhập thông tin theo biểu mẫu. Tôi sẽ không xem hoặc lưu dữ liệu bạn nhập. Nhấn \"Tiếp tục\" khi bạn làm xong.",
        }

    # Normal flow: request screenshot so vision can locate a target and we can
    # instruct with overlay.
    return {"kind": "request_screenshot"}
