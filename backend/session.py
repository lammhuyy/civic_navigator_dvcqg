from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass, field
from typing import Optional

from fastapi import WebSocket

from .agent.memory import ConversationMemory, build_memory_context
from .agent.runner import run_agent_turn
from .agent.state import AgentState
from .models.messages import ScreenshotMessage, UISyncResponseMessage


@dataclass
class AgentSession:
    session_id: str
    websocket: WebSocket
    state: AgentState
    memory: ConversationMemory
    last_seen_ts: float = field(default_factory=lambda: time.time())

    _inbox: asyncio.Queue = field(default_factory=asyncio.Queue)
    _screenshot_waiters: list[asyncio.Future] = field(default_factory=list)
    _ui_sync_waiters: list[asyncio.Future] = field(default_factory=list)

    def touch(self) -> None:
        self.last_seen_ts = time.time()

    async def put_incoming(self, msg) -> None:
        self.touch()
        # Resolve waiters for specific message types.
        if isinstance(msg, ScreenshotMessage):
            for fut in self._screenshot_waiters:
                if not fut.done():
                    fut.set_result(msg)
            self._screenshot_waiters.clear()
        elif isinstance(msg, UISyncResponseMessage):
            for fut in self._ui_sync_waiters:
                if not fut.done():
                    fut.set_result(msg)
            self._ui_sync_waiters.clear()
        else:
            await self._inbox.put(msg)

    async def wait_for_screenshot(self, timeout_s: float = 20) -> Optional[ScreenshotMessage]:
        fut: asyncio.Future = asyncio.get_running_loop().create_future()
        self._screenshot_waiters.append(fut)
        try:
            return await asyncio.wait_for(fut, timeout=timeout_s)
        except TimeoutError:
            return None

    async def wait_for_ui_sync_response(self, timeout_s: float = 3) -> Optional[UISyncResponseMessage]:
        fut: asyncio.Future = asyncio.get_running_loop().create_future()
        self._ui_sync_waiters.append(fut)
        try:
            return await asyncio.wait_for(fut, timeout=timeout_s)
        except TimeoutError:
            return None

    async def agent_loop(self) -> None:
        # Wait for the first user message to kick things off.
        try:
            while True:
                msg = await self._inbox.get()
                self.touch()
                t = getattr(msg, "type", None)
                if t == "session_init":
                    self.state["current_url"] = msg.current_url
                    self.state["memory_context"] = build_memory_context(self.state)
                    continue

                if t in ("user_message", "user_done"):
                    self.state["turn_index"] += 1
                    if t == "user_message":
                        self.memory.append_user(msg.text)
                        # Set first intent as user_intent.
                        if not self.state.get("user_intent"):
                            self.state["user_intent"] = msg.text
                    else:
                        self.memory.append_user("Xong rồi")

                    self.state["conversation_history"] = self.memory.history
                    self.state["memory_context"] = build_memory_context(self.state)
                    await run_agent_turn(
                        self.websocket,
                        self.state,
                        self.memory,
                        self.wait_for_screenshot,
                        self.wait_for_ui_sync_response,
                    )
        except asyncio.CancelledError:
            # Normal during websocket disconnect.
            return


def new_state(session_id: str) -> AgentState:
    return {
        "session_id": session_id,
        "conversation_history": [],
        "memory_context": "",
        "tool_call_history": [],
        "turn_index": 0,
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
        "ui_synced": False,
        "last_instruction_emitted": None,
        "last_overlay_label_requested": None,
    }
