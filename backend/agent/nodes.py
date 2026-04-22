from __future__ import annotations

from backend.agent.state import AgentState

from backend.agent import prompts
from backend.agent.state import Milestone
from backend.services.openrouter import OpenRouterError, call_llm
from backend.services.tavily import TavilyError, search_procedure_tutorial


async def parse_intent(user_text: str) -> tuple[str, str]:
    """Return (intent_key, procedure_name_vi)."""
    try:
        content = await call_llm(
            [
                {"role": "system", "content": prompts.PARSE_INTENT_SYSTEM},
                {"role": "user", "content": user_text},
            ],
            stream=False,
        )
        clean = (
            content.strip()
            .removeprefix("```json")
            .removeprefix("```")
            .removesuffix("```")
            .strip()
        )
        data = json.loads(clean)
        return str(data.get("intent") or "passport_registration"), str(data.get("procedure_name_vi") or "Làm hộ chiếu")
    except OpenRouterError:
        # Scaffold fallback.
        return "passport_registration", "Làm hộ chiếu"
    except Exception:  # noqa: BLE001
        return "passport_registration", "Làm hộ chiếu"


def canned_milestones(intent_key: str) -> list[Milestone]:
    if intent_key == "traffic_fine_payment":
        # Milestones for "Nộp phạt vi phạm giao thông" (mostly internal).
        titles = [
            ("Mở mục Tra cứu vi phạm", "Mở trang tra cứu/tra cứu xử phạt vi phạm giao thông và đến màn hình nhập thông tin tra cứu.", "dichvucong.gov.vn", "inform"),
            ("Tra cứu biên bản/quyết định", "Nhập thông tin tra cứu (theo hướng dẫn trên trang) và thực hiện tra cứu.", None, "handoff"),
            ("Chọn hồ sơ cần nộp phạt", "Chọn đúng trường hợp vi phạm cần thanh toán/nộp phạt.", None, "confirm"),
            ("Chọn phương thức thanh toán", "Chọn cổng/thẻ/ngân hàng và chuẩn bị thực hiện thanh toán.", None, "confirm"),
            ("Thực hiện thanh toán", "Hoàn tất thao tác thanh toán trên cổng thanh toán.", None, "confirm"),
            ("Xác nhận kết quả", "Quay lại trang kết quả và kiểm tra trạng thái đã thanh toán thành công.", None, "inform"),
        ]
    else:
        # Milestones for "Đăng ký/làm hộ chiếu" (transit to bocongan).
        titles = [
            ("Mở thủ tục hộ chiếu", "Từ DVCQG, tìm và mở thủ tục cấp hộ chiếu phổ thông.", "dichvucong.gov.vn", "inform"),
            ("Chuyển sang cổng Bộ Công an", "Đi tới trang dichvucong.bocongan.gov.vn cho thủ tục hộ chiếu.", "dichvucong.bocongan.gov.vn", "inform"),
            ("Đăng nhập", "Đăng nhập tài khoản (nếu hệ thống yêu cầu).", None, "handoff"),
            ("Điền tờ khai", "Điền thông tin tờ khai theo các mục trên biểu mẫu.", None, "handoff"),
            ("Tải ảnh/đính kèm", "Tải lên ảnh/chứng từ nếu được yêu cầu.", None, "confirm"),
            ("Nộp hồ sơ", "Kiểm tra lại và bấm nút Nộp hồ sơ/Gửi tờ khai.", None, "confirm"),
            ("Theo dõi trạng thái", "Ghi nhận mã hồ sơ (nếu có) và kiểm tra trạng thái xử lý.", None, "inform"),
        ]

    total = len(titles)
    milestones: list[Milestone] = []
    for i, (title, goal, url_contains, tier) in enumerate(titles):
        milestones.append(
            {
                "milestone_number": i + 1,
                "total_milestones": total,
                "title_vi": title,
                "goal_vi": goal,
                "expected_url_contains": url_contains,
                "action_tier": tier,  # type: ignore[assignment]
                "completed": False,
            }
        )
    return milestones


async def build_milestones(intent_key: str, procedure_name_vi: str, search_results_raw: str | None) -> list[Milestone]:
    # MVP: Use canned milestones; optionally upgrade later with LLM+search.
    _ = procedure_name_vi
    _ = search_results_raw
    return canned_milestones(intent_key)


async def search_tutorials(procedure_name_vi: str) -> tuple[str | None, str | None]:
    """Return (raw_text, warning_message_vi)."""
    try:
        return await search_procedure_tutorial(procedure_name_vi), None
    except TavilyError:
        return None, "Tôi không tìm được hướng dẫn cụ thể — tôi sẽ cố gắng dựa trên kiến thức sẵn có."


# LangGraph-compatible node wrappers
async def node_parse_intent(state: AgentState) -> dict:
    user_text = ""
    if state.get("conversation_history"):
        user_text = str(state["conversation_history"][-1].get("content") or "")
    intent_key, procedure_name_vi = await parse_intent(user_text)
    return {
        "user_intent": intent_key,
        "procedure_name": procedure_name_vi,
        "session_status": "searching",
    }


async def node_search_tutorials(state: AgentState) -> dict:
    procedure_name_vi = state.get("procedure_name") or "Gia hạn hộ chiếu"
    raw, warning = await search_tutorials(procedure_name_vi)
    return {
        "search_results_raw": raw,
        "error_message": warning,
        "session_status": "planning",
    }


async def node_build_plan(state: AgentState) -> dict:
    intent = state.get("user_intent") or "passport_renewal"
    # Refactor direction: milestones are the primary unit of interactive guidance.
    milestones = await build_milestones(intent, state.get("procedure_name") or "", state.get("search_results_raw"))
    return {
        "milestones": milestones,
        "current_milestone_index": 0,
        "session_status": "executing",
    }
