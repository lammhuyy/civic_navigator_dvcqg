from __future__ import annotations

import asyncio
import logging
import time
from dataclasses import dataclass
from urllib.parse import urlparse
from uuid import uuid4

from fastapi import WebSocket

from backend.agent.nodes import parse_intent, search_tutorials
from backend.agent.graph import GRAPH
from backend.agent.controller import (
    decide_next_action,
    evaluate_completion,
    expected_url_matches,
    get_current_context,
    is_login_context,
)
from backend.services.openrouter import OpenRouterError, call_vision
from backend.agent.state import AgentState, new_state
from backend.services.vision import default_page_analysis

logger = logging.getLogger("civic_navigator.agent")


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
    # Important: don't split by whitespace, or newlines get attached to tokens and
    # the UI looks like it line-breaks in the wrong places.
    message_id = str(uuid4())
    chunk_size = 24
    for i in range(0, len(text), chunk_size):
        await ws.send_json({"type": "agent_token", "token": text[i : i + chunk_size], "message_id": message_id})
        await asyncio.sleep(0)
    await ws.send_json({"type": "agent_message_end", "message_id": message_id})


class SessionAgent:
    def __init__(self, session: AgentSession):
        self.session = session

    def _safe_url_summary(self, url: str | None) -> str:
        if not url:
            return ""
        try:
            p = urlparse(url)
            # Avoid storing any query params in memory.
            return f"{p.scheme}://{p.netloc}{p.path}"
        except Exception:
            return ""

    def _refresh_memory_summary(self, *, page_identified: str | None = None) -> None:
        """Keep a short working memory for the current session (no personal data)."""

        st = self.session.state
        proc = st.get("procedure_name") or ""
        url = self._safe_url_summary(st.get("current_url"))

        ctx = get_current_context(st)
        if ctx:
            unit = "chặng"
            lines = [
                f"- Thủ tục: {proc}" if proc else "- Thủ tục: (chưa xác định)",
                f"- Tiến độ: {unit} {ctx['index'] + 1}/{ctx['total']}{(': ' + ctx['title_vi']) if ctx['title_vi'] else ''}",
            ]
        else:
            lines = [
                f"- Thủ tục: {proc}" if proc else "- Thủ tục: (chưa xác định)",
                "- Tiến độ: (chưa có kế hoạch)",
            ]

        if page_identified:
            lines.append(f"- Màn hình: {page_identified}")
        if url:
            lines.append(f"- Trang: {url}")

        st["memory_summary"] = "\n".join(lines[:6])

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

        # If we asked the user to describe the screen (recovery attempt 3), treat
        # the next user message as re-orientation rather than "still waiting".
        if st.get("session_status") == "awaiting_user" and st.get("recovery_attempts", 0) >= 3:
            st["recovery_attempts"] = 0
            st["session_status"] = "recovering"
            await ws_stream_text(
                self.session.websocket,
                "Cảm ơn bạn. Để tôi nhìn lại màn hình và hướng dẫn tiếp nhé.",
            )
            await self.session.websocket.send_json({"type": "clear_overlay"})
            await self.session.websocket.send_json({"type": "request_screenshot"})
            return

        # If we're waiting for the user to perform the current instruction, don't
        # restart planning. Treat common acknowledgements as "done".
        if st.get("session_status") == "awaiting_user":
            lowered = (text or "").strip().lower()
            if any(k in lowered for k in ["xong", "xong rồi", "ok", "oke", "tiếp", "tiep", "done", "đã làm", "da lam"]):
                await self.on_user_done()
                return
            await ws_stream_text(
                self.session.websocket,
                "Mình đang ở đúng bước hiện tại. Khi bạn làm xong thao tác ở bước này, hãy nhấn nút \"Tiếp tục\"/\"Xong rồi\" để mình kiểm tra và qua bước tiếp theo.",
            )
            await self._emit_current_milestone()
            return

        st["session_status"] = "parsing_intent"

        # LangGraph non-interactive phase.
        await self._status("status.searching")
        updates = await GRAPH.ainvoke(st)
        # LangGraph returns merged state; update in-place.
        st.update(updates)

        if st.get("error_message"):
            # Tavily failure warning (allowed).
            await ws_stream_text(self.session.websocket, str(st["error_message"]))

        await self._status("status.planning")
        milestones = st.get("milestones") or []

        procedure_name_vi = st.get("procedure_name") or "thủ tục"
        if not milestones:
            st["session_status"] = "idle"
            await ws_stream_text(
                self.session.websocket,
                f"Tôi chưa tạo được kế hoạch hướng dẫn cho {procedure_name_vi}. Bạn có thể nói rõ hơn bạn muốn làm thủ tục gì (và trên trang nào) không?",
            )
            return
        await ws_stream_text(
            self.session.websocket,
            f"Tôi sẽ hướng dẫn bạn thực hiện {procedure_name_vi}.\nQuy trình gồm {len(milestones)} chặng (milestone). Hãy bắt đầu thôi!",
        )
        await self._emit_current_milestone()

    async def _emit_current_milestone(self) -> None:
        st = self.session.state
        ms = st.get("milestones") or []
        idx = int(st.get("current_milestone_index") or 0)
        if idx >= len(ms):
            await self._complete()
            return

        m = ms[idx]
        self._refresh_memory_summary()
        total = len(ms) or 1
        await self.session.websocket.send_json(
            {
                "type": "step_update",
                "current_step": idx + 1,
                "total_steps": total,
                "step_label": str(m.get("title_vi") or f"Chặng {idx + 1}"),
                "action_tier": m.get("action_tier") or "inform",
            }
        )

        decision = decide_next_action(st)
        if decision.get("kind") == "start_login_handoff":
            st["login_required"] = True
            st["session_status"] = "awaiting_login"
            await self.session.websocket.send_json({"type": "login_handoff_start"})
            await ws_stream_text(
                self.session.websocket,
                "Để tiếp tục, bạn cần đăng nhập. Tôi sẽ không nhìn vào thông tin đăng nhập của bạn.\n\nVui lòng đăng nhập, sau đó nhấn \"Tôi đã đăng nhập ✓\" để tiếp tục.",
            )
            return

        if decision.get("kind") == "start_data_handoff":
            st["session_status"] = "awaiting_user"
            st["action_url"] = self._safe_url_summary(st.get("current_url"))
            await self.session.websocket.send_json(
                {"type": "handoff_start", "field_description": str(decision.get("field_description") or m.get("title_vi") or "thông tin")}
            )
            await ws_stream_text(
                self.session.websocket,
                str(decision.get("text_vi") or "")
                + (f"\n\nMục tiêu: {m.get('goal_vi','')}" if m.get("goal_vi") else ""),
            )
            return

        if decision.get("kind") == "request_screenshot":
            st["session_status"] = "executing"
            st["action_url"] = self._safe_url_summary(st.get("current_url"))
            logger.info(
                "[%s] milestone %s/%s: request_screenshot (%s)",
                self.session.session_id,
                idx + 1,
                total,
                m.get("title_vi"),
            )
            await self.session.websocket.send_json({"type": "request_screenshot"})
            return

        # Default: request screenshot.
        st["session_status"] = "executing"
        st["action_url"] = self._safe_url_summary(st.get("current_url"))
        await self.session.websocket.send_json({"type": "request_screenshot"})

    async def on_screenshot(
        self,
        data_b64: str,
        url: str,
        *,
        viewport_width: int | None = None,
        viewport_height: int | None = None,
        image_width: int | None = None,
        image_height: int | None = None,
        device_pixel_ratio: float | None = None,
    ) -> None:
        st = self.session.state
        st["current_url"] = url

        logger.info(
            "[%s] screenshot received: bytes=%s url=%s status=%s",
            self.session.session_id,
            len(data_b64 or ""),
            url,
            st.get("session_status"),
        )

        # Never accept screenshots during hard handoff states.
        if st["session_status"] in {"awaiting_login"}:
            return

        # Track URL at the moment we asked the user to act.
        if st.get("action_url") is None:
            st["action_url"] = self._safe_url_summary(url)

        ctx = get_current_context(st)
        if not ctx:
            return

        expected = ctx["expected_url_substring"]
        instruction = ctx["instruction_vi"]
        current_label = ctx["title_vi"]

        st["last_screenshot_b64"] = data_b64
        await self._status("status.analyzing")

        # Vision analysis prompt (no conversation history included, per P5).
        prompt = (
            "SYSTEM: You are analyzing a screenshot of a Vietnamese e-government website to help guide a user "
            "step-by-step. Identify the current page and the single best UI element to interact with for the CURRENT STEP.\n\n"
            "IMPORTANT:\n"
            "- Do NOT infer or extract any personal data values from the screenshot.\n"
            "- If you can't find a clear target element, set target_element.visible=false and leave bbox 0s.\n"
            "Return JSON only:\n"
            "{\n"
            '  "page_identified": "<page name in Vietnamese>",\n'
            '  "current_url_visible": "<URL shown in address bar if visible>",\n'
            '  "step_completed": true/false/null,\n'
            '  "completion_reason": "<short Vietnamese reason>",\n'
            '  "target_element": {\n'
            '    "description": "<what element should be clicked/interacted with>",\n'
            '    "visible": true/false,\n'
            '    "approximate_bbox": {"x": 0, "y": 0, "width": 0, "height": 0},\n'
            '    "css_selector_guess": "<best guess CSS selector, null if unknown>"\n'
            "  },\n"
            '  "page_matches_expected": true/false,\n'
            '  "unexpected_elements": ["<error message if any>", "<popup if any>"],\n'
            '  "confidence": "high"/"medium"/"low"\n'
            "}\n\n"
            "BBOX COORDINATES:\n"
            "- approximate_bbox must be in *viewport pixel coordinates* (top-left of the visible page).\n\n"
            "CURRENT PROCEDURE STEP:\n"
            f"{instruction}\n\n"
            "EXPECTED URL (substring, if any):\n"
            f"{expected}\n"
        )

        def _heuristic_analysis() -> dict:
            a = default_page_analysis()
            a["page_identified"] = current_label or "Không xác định"
            a["current_url_visible"] = url
            a["page_matches_expected"] = bool(expected and expected.lower() in (url or "").lower())
            # Heuristic cannot determine completion reliably.
            a["step_completed"] = None
            a["completion_reason"] = "(heuristic)"
            a["unexpected_elements"] = []
            a["confidence"] = "low"
            return a

        # If we got no meaningful screenshot payload, fall back to a URL-based heuristic.
        analysis: dict | None = None
        if not data_b64 or len(data_b64) < 100:
            analysis = _heuristic_analysis()
        else:
            for attempt, delay in [(1, 0.0), (2, 1.0), (3, 3.0)]:
                try:
                    if delay:
                        await asyncio.sleep(delay)
                    analysis = await call_vision(data_b64, prompt)
                    break
                except OpenRouterError as e:
                    # Local/dev-friendly fallback when API key isn't configured.
                    if "OPENROUTER_API_KEY" in str(e):
                        analysis = _heuristic_analysis()
                        break
                    if attempt == 3:
                        await ws_stream_text(
                            self.session.websocket,
                            "Có sự cố kết nối. Vui lòng thử lại sau ít phút.",
                        )
                        st["session_status"] = "error"
                        st["error_message"] = "openrouter_error"
                        return
                except Exception:
                    if attempt == 3:
                        analysis = _heuristic_analysis()
                        break

        # Constraint P3: discard screenshot as soon as analysis is available.
        st["last_screenshot_b64"] = None
        st["last_page_analysis"] = analysis
        self._refresh_memory_summary(page_identified=str((analysis or {}).get("page_identified") or ""))

        # Special-case: verify login completion immediately after the user says they're done.
        if st.get("login_verification_pending"):
            st["login_verification_pending"] = False
            url_l = (url or "").lower()
            still_login = any(k in url_l for k in ["dang-nhap", "login", "sso"]) or any(
                k in (analysis or {}).get("page_identified", "").lower() for k in ["đăng nhập", "dang nhap"]
            )
            if still_login:
                st["login_completed"] = False
                st["session_status"] = "awaiting_login"
                await self.session.websocket.send_json({"type": "login_handoff_start"})
                await ws_stream_text(
                    self.session.websocket,
                    "Tôi vẫn thấy bạn đang ở trang đăng nhập. Bạn thử đăng nhập lại giúp tôi nhé. Sau khi đăng nhập xong, nhấn \"Tôi đã đăng nhập ✓\" để tiếp tục.",
                )
                return

            st["login_completed"] = True
            st["session_status"] = "executing"
            # After login completes, continue within the same context unless the
            # current context was "Đăng nhập" itself.
            if is_login_context(ctx["title_vi"], url):
                st["current_milestone_index"] = int(st.get("current_milestone_index") or 0) + 1
                await self._emit_current_milestone()
            else:
                # Just re-emit current context.
                await self._emit_current_milestone()
            return

        await self.session.websocket.send_json({"type": "clear_overlay"})
        if analysis and analysis.get("target_element"):
            target = analysis.get("target_element") or {}
            bbox = target.get("approximate_bbox")
            selector = target.get("css_selector_guess")

            # If the model returned bbox in screenshot pixel coordinates (common),
            # scale it back into viewport CSS pixels.
            if isinstance(bbox, dict) and viewport_width and image_width and image_width > 0:
                try:
                    x = float(bbox.get("x") or 0)
                    y = float(bbox.get("y") or 0)
                    w = float(bbox.get("width") or 0)
                    h = float(bbox.get("height") or 0)

                    # Heuristic: values bigger than viewport imply image-pixels.
                    if x > viewport_width * 1.2 or w > viewport_width * 1.2:
                        sx = float(viewport_width) / float(image_width)
                        bbox = {"x": x * sx, "y": y * sx, "width": w * sx, "height": h * sx}
                except Exception:
                    pass
            bbox_ok = False
            if isinstance(bbox, dict):
                try:
                    bbox_ok = float(bbox.get("width") or 0) > 1 and float(bbox.get("height") or 0) > 1
                except Exception:
                    bbox_ok = False

            if (target.get("visible") is True) and (bbox_ok or selector):
                await self.session.websocket.send_json(
                    {
                        "type": "inject_overlay",
                        "label": str(target.get("description") or "Nhấn vào đây"),
                        "bbox": bbox,
                        "selector": selector,
                    }
                )

        if st["session_status"] == "verifying" or st["session_status"] == "recovering":
            await self._handle_verification_result(analysis)
            return

        # Execute instruction for this milestone.
        ms = st.get("milestones") or []
        mi = int(st.get("current_milestone_index") or 0)
        m = ms[mi]
        suffix = "\n\nKhi bạn làm xong chặng này, nhấn \"Tiếp tục\" để tôi kiểm tra và qua chặng tiếp theo."
        await ws_stream_text(self.session.websocket, str(m.get("goal_vi") or "") + suffix)
        st["session_status"] = "awaiting_user"
        return

    async def _handle_verification_result(self, analysis: dict | None) -> None:
        st = self.session.state
        ctx = get_current_context(st)
        if not ctx:
            return

        expected_ok = expected_url_matches(ctx["expected_url_substring"], st.get("current_url"))
        step_completed = (analysis or {}).get("step_completed")
        ok, _reason = evaluate_completion(
            action_tier=ctx["action_tier"],
            expected_ok=expected_ok,
            step_completed=step_completed,
            url_before_action=st.get("action_url"),
            current_url=self._safe_url_summary(st.get("current_url")),
            unexpected_elements=(analysis or {}).get("unexpected_elements") or [],
        )
        if ok:
            st["session_status"] = "executing"
            st["recovery_attempts"] = 0
            st["action_url"] = None
            st["current_milestone_index"] = int(st.get("current_milestone_index") or 0) + 1
            await self._emit_current_milestone()
            return

        # Mismatch -> recover.
        st["recovery_attempts"] = int(st.get("recovery_attempts") or 0) + 1
        if st["recovery_attempts"] <= 2:
            st["session_status"] = "recovering"
            await self._status("status.recovering")
            await ws_stream_text(
                self.session.websocket,
                "Tôi chưa thấy bạn hoàn tất đúng bước này. Để tôi kiểm tra lại màn hình nhé...",
            )
            await self.session.websocket.send_json({"type": "request_screenshot"})
            return

        # Attempt 3: ask user description.
        st["session_status"] = "awaiting_user"
        await ws_stream_text(
            self.session.websocket,
            "Tôi gặp khó khăn với bước này. Bạn có thể mô tả bạn đang thấy gì trên màn hình không?",
        )

    async def on_user_done(self) -> None:
        st = self.session.state
        if st["session_status"] == "awaiting_login":
            # Don't assume login succeeded. Verify with a screenshot first.
            st["login_verification_pending"] = True
            st["session_status"] = "verifying"
            await self.session.websocket.send_json({"type": "login_handoff_end"})
            await self._status("status.verifying")
            await self.session.websocket.send_json({"type": "request_screenshot"})
            return

        # End personal-data handoff.
        if st["session_status"] == "awaiting_user":
            # Only send handoff_end if this milestone was a handoff.
            ms = st.get("milestones") or []
            mi = int(st.get("current_milestone_index") or 0)
            tier = None
            if 0 <= mi < len(ms):
                tier = ms[mi].get("action_tier")
            st["session_status"] = "verifying"
            await self._status("status.verifying")
            if tier == "handoff":
                await self.session.websocket.send_json({"type": "handoff_end"})
            await self.session.websocket.send_json({"type": "request_screenshot"})
            return

        # Confirm step completion -> verify.
        if st["session_status"] == "awaiting_user":
            st["session_status"] = "verifying"
            await self._status("status.verifying")
            await self.session.websocket.send_json({"type": "request_screenshot"})
            return

    async def on_user_cant_find(self, text: str | None = None) -> None:
        st = self.session.state
        # Escalation path when the user can't find the target element.
        if st.get("session_status") not in {"awaiting_user", "verifying", "recovering"}:
            return

        st["recovery_attempts"] = int(st.get("recovery_attempts") or 0) + 1
        st["session_status"] = "recovering"
        await self._status("status.recovering")
        extra = f"\n\nGhi chú của bạn: {text}" if text else ""
        await ws_stream_text(
            self.session.websocket,
            "Không sao. Tôi sẽ nhìn lại màn hình để chỉ đúng vị trí hơn. Bạn giữ nguyên trang hiện tại (hoặc cuộn tới khu vực bạn đang nhìn thấy), rồi tôi sẽ đánh dấu lại." + extra,
        )
        await self.session.websocket.send_json({"type": "clear_overlay"})
        await self.session.websocket.send_json({"type": "request_screenshot"})

    async def _complete(self) -> None:
        st = self.session.state
        st["session_status"] = "complete"
        procedure_name = st.get("procedure_name") or "thủ tục"
        completion_details = "(Chưa có tóm tắt tự động từ màn hình.)"
        await ws_stream_text(
            self.session.websocket,
            f"✓ Hoàn thành! Bạn đã nộp hồ sơ {procedure_name} thành công.\n\n{completion_details}\n\nNếu bạn cần làm thêm thủ tục khác, hãy cho tôi biết nhé.",
        )
        await self.session.websocket.send_json(
            {
                "type": "procedure_complete",
                "procedure_name_vi": procedure_name,
                "summary": completion_details,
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
