from __future__ import annotations

from typing import Any, Literal, TypedDict

from pydantic import BaseModel, Field


# Frontend -> Backend
class SessionInitMessage(BaseModel):
    type: Literal["session_init"]
    session_id: str
    current_url: str


class UserMessage(BaseModel):
    type: Literal["user_message"]
    text: str


class ScreenshotMessage(BaseModel):
    type: Literal["screenshot"]
    data: str
    width: int
    height: int
    image_width: int | None = None
    image_height: int | None = None
    device_pixel_ratio: float | None = None
    url: str
    timestamp: int | None = None


class UserDoneMessage(BaseModel):
    type: Literal["user_done"]


class UserCantFindMessage(BaseModel):
    type: Literal["user_cant_find"]
    text: str | None = None


ClientMessage = SessionInitMessage | UserMessage | ScreenshotMessage | UserDoneMessage | UserCantFindMessage


# Backend -> Frontend
class AgentTokenMessage(BaseModel):
    type: Literal["agent_token"]
    token: str
    message_id: str | None = None


class AgentMessageEnd(BaseModel):
    type: Literal["agent_message_end"]
    message_id: str | None = None


class SystemStatusMessage(BaseModel):
    type: Literal["system_status"]
    text: str


class StepUpdateMessage(BaseModel):
    type: Literal["step_update"]
    current_step: int
    total_steps: int
    step_label: str
    action_tier: Literal["inform", "confirm", "handoff"]


class RequestScreenshotMessage(BaseModel):
    type: Literal["request_screenshot"]


class InjectOverlayMessage(BaseModel):
    type: Literal["inject_overlay"]
    label: str
    bbox: dict[str, float] | None = None
    selector: str | None = None


class ClearOverlayMessage(BaseModel):
    type: Literal["clear_overlay"]


class LoginHandoffStart(BaseModel):
    type: Literal["login_handoff_start"]


class LoginHandoffEnd(BaseModel):
    type: Literal["login_handoff_end"]


class HandoffStart(BaseModel):
    type: Literal["handoff_start"]
    field_description: str = Field(..., description="Vietnamese field description")


class HandoffEnd(BaseModel):
    type: Literal["handoff_end"]


class ProcedureComplete(BaseModel):
    type: Literal["procedure_complete"]
    procedure_name_vi: str
    summary: str


class ConnectedMessage(BaseModel):
    type: Literal["connected"]
    session_id: str


ServerMessage = (
    AgentTokenMessage
    | AgentMessageEnd
    | SystemStatusMessage
    | StepUpdateMessage
    | RequestScreenshotMessage
    | InjectOverlayMessage
    | ClearOverlayMessage
    | LoginHandoffStart
    | LoginHandoffEnd
    | HandoffStart
    | HandoffEnd
    | ProcedureComplete
    | ConnectedMessage
)


class RawMessage(TypedDict, total=False):
    type: str
    # other fields are arbitrary
    payload: Any
