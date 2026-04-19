from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass

from fastapi import WebSocket

from backend.agent.nodes import build_procedure_plan, parse_intent, search_tutorials
from backend.agent.state import AgentState, new_state


STATUS = {
    "status.searching": "Đang tìm hiểu quy trình...",
    "status.planning": "Đang lập kế hoạch hướng dẫn...",
    "status.analyzing": "Đang xem màn hình...",
    "status.verifying": "Đang kiểm tra kết quả...",
    "status.recovering": "Đang điều chỉnh...",
    "status.ready": "Sẵn sàng hỗ trợ",
}


@dataclass
class AgentSession:
    session_id: str
    websocket: WebSocket
    state: AgentState
    created_at: float
    last_activity: float


async def ws_stream_text(ws: WebSocket, text: str) -> None:
    # Stream in small chunks to match the frontend token protocol.
    for part in text.split(" "):
        await ws.send_json({"type": "agent_token", "token": (part + " ")})
        await asyncio.sleep(0)
    await ws.send_json({"type": "agent_message_end"})


class SessionAgent:
    def __init__(self, session: AgentSession):
        self.session = session

    async def _status(self, key: str) -> None:
        await self.session.websocket.send_json({"type": "system_status", "text": STATUS[key]})

    async def on_session_init(self, current_url: str) -> None:
        self.session.state["current_url"] = current_url
        await self._status("status.ready")
        # Greeting is UI-critical copy: keep exact.
        await ws_stream_text(
            self.session.websocket,
            "Xin chào! Tôi là Civic Navigator, trợ lý giúp bạn thực hiện các thủ tục hành chính trên Cổng Dịch vụ công Quốc Gia.\n\nBạn muốn làm thủ tục gì hôm nay?",
        )

    async def on_user_message(self, text: str) -> None:
        st = self.session.state
        st["conversation_history"].append({"role": "user", "content": text})
        st["session_status"] = "parsing_intent"

        intent_key, procedure_name_vi = await parse_intent(text)
        st["user_intent"] = intent_key
        st["procedure_name"] = procedure_name_vi

        st["session_status"] = "searching"
        await self._status("status.searching")
        raw, warning = await search_tutorials(procedure_name_vi)
        st["search_results_raw"] = raw
        if warning:
            await ws_stream_text(self.session.websocket, warning)

        st["session_status"] = "planning"
        await self._status("status.planning")
        steps = await build_procedure_plan(intent_key, raw)
        st["procedure_steps"] = steps
        st["current_step_index"] = 0

        await ws_stream_text(
            self.session.websocket,
            f"Tôi sẽ hướng dẫn bạn thực hiện {procedure_name_vi}. Quy trình gồm {len(steps)} bước. Hãy bắt đầu thôi!",
        )
        await self._emit_current_step()

    async def _emit_current_step(self) -> None:
        st = self.session.state
        if not st["procedure_steps"]:
            return
        idx = st["current_step_index"]
        if idx >= len(st["procedure_steps"]):
            await self._complete()
            return
        step = st["procedure_steps"][idx]
        await self.session.websocket.send_json(
            {
                "type": "step_update",
                "current_step": step["step_number"],
                "total_steps": step["total_steps"],
                "step_label": step["label_vi"],
                "action_tier": step["action_tier"],
            }
        )

        # In the base frame, we demonstrate login hard-handoff on step 2.
        if step["label_vi"].lower().find("đăng nhập") != -1 and not st["login_completed"]:
            st["login_required"] = True
            st["session_status"] = "awaiting_login"
            await self.session.websocket.send_json({"type": "login_handoff_start"})
            await ws_stream_text(
                self.session.websocket,
                "Để tiếp tục, bạn cần đăng nhập vào Cổng Dịch vụ công Quốc Gia.\n\nTôi sẽ không nhìn vào thông tin đăng nhập của bạn.\n\nVui lòng đăng nhập, sau đó nhấn \"Đã đăng nhập\" để tiếp tục.",
            )
            return

        # Otherwise, request a screenshot to drive the UI loop.
        st["session_status"] = "executing"
        await self.session.websocket.send_json({"type": "request_screenshot"})

    async def on_screenshot(self, data_b64: str, url: str) -> None:
        st = self.session.state
        st["current_url"] = url
        st["last_screenshot_b64"] = data_b64
        await self._status("status.analyzing")
        # Hard constraint P3: do not store screenshots to disk.
        # Base frame: no vision call yet; discard immediately.
        st["last_screenshot_b64"] = None

        idx = st["current_step_index"]
        step = st["procedure_steps"][idx]
        await self.session.websocket.send_json({"type": "clear_overlay"})
        await ws_stream_text(self.session.websocket, step["instruction_vi"])

        if step["action_tier"] == "inform":
            # Auto-advance quickly in the scaffold.
            await asyncio.sleep(0.2)
            st["current_step_index"] += 1
            await self._emit_current_step()
            return

        st["session_status"] = "awaiting_user"

    async def on_user_done(self) -> None:
        st = self.session.state
        if st["session_status"] == "awaiting_login":
            st["login_completed"] = True
            st["session_status"] = "verifying"
            await self.session.websocket.send_json({"type": "login_handoff_end"})
            await self._status("status.verifying")
            # Continue to next step after login.
            st["current_step_index"] += 1
            await self._emit_current_step()
            return

        if st["session_status"] in {"awaiting_user", "executing", "verifying"}:
            st["current_step_index"] += 1
            await self._emit_current_step()

    async def _complete(self) -> None:
        st = self.session.state
        st["session_status"] = "complete"
        procedure_name = st.get("procedure_name") or "thủ tục"
        await ws_stream_text(
            self.session.websocket,
            f"✓ Hoàn thành! Bạn đã nộp hồ sơ {procedure_name} thành công.\n\nNếu bạn cần làm thêm thủ tục khác, hãy cho tôi biết nhé.",
        )
        await self.session.websocket.send_json(
            {
                "type": "procedure_complete",
                "procedure_name_vi": procedure_name,
                "summary": "(Scaffold) Chưa có tóm tắt tự động từ màn hình.",
            }
        )


def new_session(session_id: str, ws: WebSocket) -> AgentSession:
    now = time.time()
    return AgentSession(
        session_id=session_id,
        websocket=ws,
        state=new_state(session_id),
        created_at=now,
        last_activity=now,
    )
