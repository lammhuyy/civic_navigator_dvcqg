from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Config:
    openrouter_api_key: str | None
    tavily_api_key: str | None
    openrouter_base_url: str
    openrouter_model: str


def load_config() -> Config:
    return Config(
        openrouter_api_key=os.getenv("OPENROUTER_API_KEY"),
        tavily_api_key=os.getenv("TAVILY_API_KEY"),
        openrouter_base_url=os.getenv("OPENROUTER_BASE_URL", "https://openrouter.ai/api/v1"),
        # openrouter_model=os.getenv("OPENROUTER_MODEL", "google/gemini-2.0-flash-001"),
        openrouter_model=os.getenv("OPENROUTER_MODEL", "openai/gpt-5.4-mini"),
    )


CONFIG = load_config()
