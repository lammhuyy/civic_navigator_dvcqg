from __future__ import annotations

from backend.config import CONFIG


class TavilyError(RuntimeError):
    pass


async def search_procedure_tutorial(procedure_name_vi: str) -> str:
    if not CONFIG.tavily_api_key:
        raise TavilyError("TAVILY_API_KEY is not set")

    # tavily-python is synchronous; keep usage minimal in the scaffold.
    from tavily import TavilyClient  # type: ignore

    client = TavilyClient(api_key=CONFIG.tavily_api_key)
    queries = [
        f"hướng dẫn {procedure_name_vi} dichvucong.gov.vn 2024",
        f"{procedure_name_vi} cổng dịch vụ công quốc gia các bước thực hiện",
    ]
    all_results: list[str] = []
    for query in queries:
        result = client.search(
            query=query,
            search_depth="advanced",
            max_results=3,
            include_answer=True,
        )
        for r in result.get("results", []):
            all_results.append(f"SOURCE: {r['url']}\n{r['content']}")
    return "\n\n---\n\n".join(all_results)
