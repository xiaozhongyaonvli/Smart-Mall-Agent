"""查询分析与改写节点 — 将用户查询改写为多个检索变体。"""

from __future__ import annotations

import json
from pathlib import Path

from langchain_core.messages import HumanMessage
from loguru import logger

from core.llm_provider import get_llm
from core.exceptions import LLMProviderError
from models.enums import IntentType, RetrievalPath
from models.state import AgentState

_PROMPT_PATH = Path(__file__).resolve().parents[2] / "config" / "prompts" / "query_rewriter.txt"

# 意图到默认检索路径的映射
_INTENT_TO_RETRIEVAL_PATH: dict[IntentType, RetrievalPath] = {
    IntentType.PRODUCT_CONSULT: RetrievalPath.HYBRID,
    IntentType.COMPARISON: RetrievalPath.STRUCTURED,
    IntentType.RECOMMENDATION: RetrievalPath.HYBRID,
    IntentType.ORDER_QUERY: RetrievalPath.SEMANTIC,
    IntentType.COMPLAINT: RetrievalPath.SEMANTIC,
    IntentType.CHITCHAT: RetrievalPath.SEMANTIC,
    IntentType.OTHER: RetrievalPath.SEMANTIC,
}


def _load_prompt() -> str:
    """加载查询改写 prompt 模板。"""
    return _PROMPT_PATH.read_text(encoding="utf-8")


def _format_history(history: list[dict]) -> str:
    """格式化对话历史。"""
    if not history:
        return "(无)"
    lines = []
    for turn in history[-4:]:
        role = turn.get("role", "unknown")
        content = turn.get("content", "")
        lines.append(f"{role}: {content}")
    return "\n".join(lines)


def _parse_rewrite_response(raw: str) -> dict:
    """解析 LLM 输出的查询改写 JSON。"""
    text = raw.strip()
    if "```json" in text:
        text = text.split("```json", 1)[1]
        text = text.split("```", 1)[0]
    elif "```" in text:
        text = text.split("```", 1)[1]
        text = text.split("```", 1)[0]

    return json.loads(text.strip())


def analyze_query(state: AgentState) -> dict:
    """查询分析与改写节点。

    根据用户原始查询和意图，调用 LLM 生成多个检索查询变体，
    同时确定检索路径（structured / semantic / hybrid）和目标类目。

    Returns
    -------
    dict
        包含 rewritten_queries, metadata (含 retrieval_path, target_category), current_node
    """
    user_query: str = state.get("user_query", "")
    intent: IntentType = state.get("intent", IntentType.OTHER)
    history: list[dict] = state.get("conversation_history", [])
    metadata: dict = dict(state.get("metadata", {}))

    logger.info("analyze_query | query={}... intent={}", user_query[:60], intent.value)

    try:
        prompt_template = _load_prompt()
        prompt_text = prompt_template.format(
            user_query=user_query,
            intent=intent.value,
            conversation_history=_format_history(history),
        )

        llm = get_llm(temperature=0.2, max_tokens=512)
        response = llm.invoke([HumanMessage(content=prompt_text)])
        data = _parse_rewrite_response(response.content)

        rewritten_queries = data.get("rewritten_queries", [user_query])
        target_categories = data.get("target_categories", [])
        target_content_types = data.get("target_content_types", [])

        # 至少保留原始查询
        if not rewritten_queries:
            rewritten_queries = [user_query]

        # 确定检索路径
        retrieval_path = _INTENT_TO_RETRIEVAL_PATH.get(intent, RetrievalPath.SEMANTIC)

        metadata["retrieval_path"] = retrieval_path.value
        metadata["target_category"] = target_categories[0] if target_categories else None
        metadata["target_content_types"] = target_content_types

        logger.info(
            "analyze_query | 改写数={} path={} category={}",
            len(rewritten_queries),
            retrieval_path.value,
            metadata.get("target_category"),
        )

        return {
            "rewritten_queries": rewritten_queries,
            "metadata": metadata,
            "current_node": "query_analyzer",
        }

    except (json.JSONDecodeError, KeyError) as exc:
        logger.error("查询改写输出解析失败: {}, 降级使用原始查询", exc)
        retrieval_path = _INTENT_TO_RETRIEVAL_PATH.get(intent, RetrievalPath.SEMANTIC)
        metadata["retrieval_path"] = retrieval_path.value
        metadata["target_category"] = None
        return {
            "rewritten_queries": [user_query],
            "metadata": metadata,
            "current_node": "query_analyzer",
        }

    except LLMProviderError as exc:
        logger.error("查询改写 LLM 调用失败: {}", exc)
        retrieval_path = _INTENT_TO_RETRIEVAL_PATH.get(intent, RetrievalPath.SEMANTIC)
        metadata["retrieval_path"] = retrieval_path.value
        metadata["target_category"] = None
        return {
            "rewritten_queries": [user_query],
            "metadata": metadata,
            "current_node": "query_analyzer",
            "error": f"查询改写 LLM 失败: {exc}",
        }
