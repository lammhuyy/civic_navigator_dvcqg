from __future__ import annotations

import asyncio
import time
from typing import Dict

from fastapi import FastAPI, WebSocket, WebSocketDisconnect

import contextlib

from . import config
from .models.messages import parse_client_message
from .session import AgentSession, new_state
from .agent.memory import ConversationMemory


app = FastAPI(title="Civic Navigator Backend")


_sessions: Dict[str, AgentSession] = {}


@app.get("/health")
async def health():
    return {"status": "ok"}


async def _session_gc_loop() -> None:
    while True:
        await asyncio.sleep(30)
        now = time.time()
        to_delete = []
        for sid, sess in list(_sessions.items()):
            if now - sess.last_seen_ts > config.SESSION_TTL_SECONDS:
                to_delete.append(sid)
        for sid in to_delete:
            _sessions.pop(sid, None)


@app.on_event("startup")
async def _startup() -> None:
    asyncio.create_task(_session_gc_loop())


@app.websocket("/ws/{session_id}")
async def ws(session_id: str, websocket: WebSocket):
    await websocket.accept()

    # Create/replace session on connect.
    state = new_state(session_id)
    memory = ConversationMemory([])
    sess = AgentSession(session_id=session_id, websocket=websocket, state=state, memory=memory)
    _sessions[session_id] = sess

    await websocket.send_json({"type": "connected", "session_id": session_id})

    agent_task = asyncio.create_task(sess.agent_loop())
    try:
        while True:
            data = await websocket.receive_json()
            msg = parse_client_message(data)
            await sess.put_incoming(msg)
    except WebSocketDisconnect:
        pass
    finally:
        agent_task.cancel()
        # CancelledError inherits from BaseException, not Exception.
        # Suppress it so normal disconnects don't surface as backend errors.
        with contextlib.suppress(asyncio.CancelledError):
            await agent_task
