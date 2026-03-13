"""回复生成节点 — 基于检索上下文和工具结果生成客服回复。"""

from __future__ import annotations

import json
from pathlib import Path

from langchain_core.messages import HumanMessage
from loguru import logger

from config import settings
from core.llm_provider import get_llm
from core.exceptions import LLMProviderError
from models.enums import IntentType
from models.state import AgentState

_PROMPT_PATH = (
    Path(__file__).resolve().parents[2] / "config" / "prompts" / "response_generator.txt"
)

# 被 guard_rail 拦截时的拒绝回复
_BLOCKED_RESPONSE = (
    "抱歉，您的消息包含了我无法处理的内容。"
    "如有正常的购物咨询需求，请重新描述您的问题，我很乐意为您服务。"
)

# 空输入时的提示
_EMPTY_INPUT_RESPONSE = "您好！请问有什么可以帮助您的呢？"


def _load_prompt() -> str:
    """加载回复生成 prompt 模板。"""
    return _PROMPT_PATH.read_text(encoding="utf-8")


def _format_history(history: list[dict]) -> str:
    """格式化对话历史。"""
    if not history:
        return "(无)"
    lines = []
    for turn in history[-8:]:  # 最近 8 轮
        role = turn.get("role", "unknown")
        content = turn.get("content", "")
        lines.append(f"{role}: {content}")
    return "\n".join(lines)


def _format_chunks(chunks: list[dict]) -> str:
    """格式化检索到的文本片段。"""
    if not chunks:
        return "(无相关检索结果)"
    parts = []
    for i, chunk in enumerate(chunks[:8], 1):  # 最多 8 个
        content = chunk.get("content", chunk.get("text", ""))
        source = chunk.get("source", "知识库")
        score = chunk.get("score", "")
        score_str = f" (相关度: {score:.2f})" if isinstance(score, float) else ""
        parts.append(f"[{i}] {content}\n   — 来源: {source}{score_str}")
    return "\n\n".join(parts)


def _format_graph_context(graph_ctx: list[dict]) -> str:
    """格式化图谱结构化知识。"""
    if not graph_ctx:
        return "(无图谱知识)"
    parts = []
    for item in graph_ctx[:6]:
        entity = item.get("entity", "")
        relations = item.get("relations", [])
        if relations:
            rel_strs = [f"  - {r}" for r in relations[:5]]
            parts.append(f"● {entity}\n" + "\n".join(rel_strs))
        else:
            parts.append(f"● {entity}")
    return "\n\n".join(parts)


def _format_tool_results(results: list[dict]) -> str:
    """格式化工具调用结果。"""
    if not results:
        return ""
    parts = []
    for r in results:
        tool_name = r.get("tool_name", "unknown")
        status = r.get("status", "unknown")
        if status == "success":
            data = r.get("data", {})
            parts.append(f"[工具:{tool_name}] 查询成功:\n{json.dumps(data, ensure_ascii=False, indent=2)}")
        else:
            error = r.get("error", "未知错误")
            parts.append(f"[工具:{tool_name}] 查询失败: {error}")
    return "\n\n".join(parts)


def generate_response(state: AgentState) -> dict:
    """回复生成节点 — 综合上下文生成最终客服回复。

    回复策略因意图而异:
    - 被拦截 → 返回固定拒绝消息
    - 闲聊 → 友善简短回复
    - 商品咨询/对比/推荐 → 基于知识上下文回答
    - 订单查询/投诉 → 基于工具结果回答

    Returns
    -------
    dict
        包含 response, current_node
    """
    guardrail_flags: list[str] = state.get("guardrail_flags", [])
    user_query: str = state.get("user_query", "")
    intent: IntentType = state.get("intent", IntentType.OTHER)
    history: list[dict] = state.get("conversation_history", [])
    fused_context: list[dict] = state.get("fused_context", [])
    graph_context: list[dict] = state.get("graph_context", [])
    retrieved_chunks: list[dict] = state.get("retrieved_chunks", [])
    tool_results: list[dict] = state.get("tool_results", [])

    logger.info("generate_response | intent={} query={}...", intent.value, user_query[:60])

    # 被 guard_rail_in 拦截
    if "blocked" in guardrail_flags:
        logger.info("generate_response | 输入被拦截，返回拒绝回复")
        return {"response": _BLOCKED_RESPONSE, "current_node": "response_generator"}

    # 空输入
    if "empty_input" in guardrail_flags or not user_query.strip():
        return {"response": _EMPTY_INPUT_RESPONSE, "current_node": "response_generator"}

    # 使用 fused_context 作为主要上下文，降级到 retrieved_chunks
    context_chunks = fused_context if fused_context else retrieved_chunks

    try:
        prompt_template = _load_prompt()

        # 工具结果补充到上下文
        tool_section = _format_tool_results(tool_results)
        chunks_section = _format_chunks(context_chunks)
        if tool_section:
            chunks_section = f"{chunks_section}\n\n### 工具查询结果\n{tool_section}"

        prompt_text = prompt_template.format(
            intent=intent.value,
            user_query=user_query,
            graph_context=_format_graph_context(graph_context),
            retrieved_chunks=chunks_section,
            conversation_history=_format_history(history),
        )

        llm = get_llm(temperature=settings.temperature, max_tokens=settings.max_tokens)
        response = llm.invoke([HumanMessage(content=prompt_text)])
        reply = response.content.strip()

        logger.info("generate_response | 回复长度={}", len(reply))

        return {
            "response": reply,
            "current_node": "response_generator",
        }

    except LLMProviderError as exc:
        logger.error("回复生成 LLM 调用失败: {}", exc)
        return {
            "response": "抱歉，系统暂时遇到问题，请稍后再试或联系人工客服。",
            "current_node": "response_generator",
            "error": f"回复生成失败: {exc}",
        }
    except Exception as exc:
        logger.error("回复生成未知异常: {}", exc)
        return {
            "response": "抱歉，系统暂时遇到问题，请稍后再试或联系人工客服。",
            "current_node": "response_generator",
            "error": str(exc),
        }
