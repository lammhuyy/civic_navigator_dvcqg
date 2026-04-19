from __future__ import annotations

import asyncio
import time
from typing import Any

from dotenv import load_dotenv
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware

from backend.agent.runner import SessionAgent, new_session
from backend.models.messages import (
    ScreenshotMessage,
    SessionInitMessage,
    UserDoneMessage,
    UserMessage,
)

load_dotenv()

app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


SESSION_TTL_SECONDS = 600
_SESSIONS: dict[str, Any] = {}


@app.on_event("startup")
async def _startup() -> None:
    async def cleanup_loop() -> None:
        while True:
            await asyncio.sleep(30)
            now = time.time()
            expired = [sid for sid, sess in _SESSIONS.items() if now - sess.last_activity > SESSION_TTL_SECONDS]
            for sid in expired:
                _SESSIONS.pop(sid, None)

    asyncio.create_task(cleanup_loop())


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@app.websocket("/ws/{session_id}")
async def ws(session_id: str, websocket: WebSocket) -> None:
    await websocket.accept()

    session = _SESSIONS.get(session_id)
    if session is None:
        session = new_session(session_id, websocket)
        _SESSIONS[session_id] = session
    else:
        # Reconnect: replace websocket handle.
        session.websocket = websocket

    agent = SessionAgent(session)
    await websocket.send_json({"type": "connected", "session_id": session_id})

    try:
        while True:
            raw = await websocket.receive_json()
            session.last_activity = time.time()
            msg_type = raw.get("type")

            if msg_type == "session_init":
                msg = SessionInitMessage.model_validate(raw)
                await agent.on_session_init(msg.current_url)
                continue

            if msg_type == "user_message":
                msg = UserMessage.model_validate(raw)
                await agent.on_user_message(msg.text)
                continue

            if msg_type == "screenshot":
                msg = ScreenshotMessage.model_validate(raw)
                await agent.on_screenshot(msg.data, msg.url)
                continue

            if msg_type == "user_done":
                _ = UserDoneMessage.model_validate(raw)
                await agent.on_user_done()
                continue

            await websocket.send_json({"type": "system_status", "text": f"(Scaffold) Unknown message: {msg_type}"})

    except WebSocketDisconnect:
        # Session remains in memory for TTL.
        return
