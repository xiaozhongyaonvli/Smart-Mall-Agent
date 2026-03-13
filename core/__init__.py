"""核心模块 — 导出 LLM 与 Embedding 工厂函数。"""

from core.llm_provider import get_llm
from core.embeddings import get_embeddings

__all__ = ["get_llm", "get_embeddings"]
