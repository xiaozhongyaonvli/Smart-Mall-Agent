"""健康检查接口。"""

from __future__ import annotations

from fastapi import APIRouter

from config import settings
from models.schemas import HealthResponse

router = APIRouter(tags=["health"])


@router.get("/api/v1/health", response_model=HealthResponse)
async def health_check() -> HealthResponse:
    """系统健康检查。"""
    components: dict = {}

    # 检查 LLM 配置
    components["llm"] = {
        "status": "configured" if settings.openai_api_key else "not_configured",
        "model": settings.openai_model_name,
    }

    # 检查知识库
    try:
        from api.deps import get_index_builder

        builder = get_index_builder()
        stats = builder.get_stats()
        components["knowledge_base"] = {"status": "ok", "stats": stats}
    except Exception:
        components["knowledge_base"] = {"status": "unavailable"}

    # 检查工具注册
    try:
        from tools import ToolRegistry

        tools = ToolRegistry.list_tools()
        components["tools"] = {"status": "ok", "count": len(tools), "names": [t["name"] for t in tools]}
    except Exception:
        components["tools"] = {"status": "unavailable"}

    overall = "healthy" if components.get("llm", {}).get("status") == "configured" else "degraded"

    return HealthResponse(
        status=overall,
        version=settings.app_version,
        components=components,
    )
