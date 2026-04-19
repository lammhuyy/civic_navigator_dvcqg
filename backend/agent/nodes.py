from __future__ import annotations

import json

from backend.agent import prompts
from backend.agent.state import ProcedureStep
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
        return str(data.get("intent") or "passport_renewal"), str(data.get("procedure_name_vi") or "Gia hạn hộ chiếu")
    except OpenRouterError:
        # Scaffold fallback.
        return "passport_renewal", "Gia hạn hộ chiếu"
    except Exception:  # noqa: BLE001
        return "passport_renewal", "Gia hạn hộ chiếu"


async def search_tutorials(procedure_name_vi: str) -> tuple[str | None, str | None]:
    """Return (raw_text, warning_message_vi)."""
    try:
        return await search_procedure_tutorial(procedure_name_vi), None
    except TavilyError:
        return None, "Tôi không tìm được hướng dẫn cụ thể — tôi sẽ cố gắng dựa trên kiến thức sẵn có."


def canned_passport_steps() -> list[ProcedureStep]:
    # Minimal, safe steps for the base frame. Real steps come from LLM + search.
    steps: list[ProcedureStep] = [
        {
            "step_number": 1,
            "total_steps": 3,
            "label_vi": "Mở trang thủ tục",
            "expected_url_pattern": "dichvucong.gov.vn",
            "action_tier": "inform",
            "instruction_vi": "Bạn đang ở Cổng Dịch vụ công Quốc Gia. Bây giờ mình sẽ tìm mục thủ tục hộ chiếu.",
            "field_name": None,
            "is_personal_data": False,
            "completed": False,
        },
        {
            "step_number": 2,
            "total_steps": 3,
            "label_vi": "Đăng nhập",
            "expected_url_pattern": "dang-nhap",
            "action_tier": "handoff",
            "instruction_vi": "Để tiếp tục, bạn cần đăng nhập vào Cổng Dịch vụ công Quốc Gia.",
            "field_name": None,
            "is_personal_data": True,
            "completed": False,
        },
        {
            "step_number": 3,
            "total_steps": 3,
            "label_vi": "Nộp hồ sơ",
            "expected_url_pattern": "ho-so",
            "action_tier": "confirm",
            "instruction_vi": "Khi bạn đã vào đúng trang nộp hồ sơ, hãy bấm nút 'Tiếp theo' hoặc 'Nộp hồ sơ'. Nhấn 'Xong rồi' khi bạn đã thực hiện.",
            "field_name": None,
            "is_personal_data": False,
            "completed": False,
        },
    ]
    return steps


async def build_procedure_plan(_intent_key: str, _search_results_raw: str | None) -> list[ProcedureStep]:
    # Scaffold: return canned steps for now.
    return canned_passport_steps()
