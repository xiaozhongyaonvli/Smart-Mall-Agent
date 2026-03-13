"""AgentState — LangGraph 工作流状态定义。"""

from __future__ import annotations

from typing import Any, Optional, TypedDict

from models.enums import EscalationReason, IntentType


class AgentState(TypedDict, total=False):
    """LangGraph 工作流的共享状态。

    使用 ``total=False`` 使所有字段在初始化时可选，
    各节点按需写入自己负责的字段。
    """

    # ---- 会话基础 ----
    session_id: str
    user_query: str
    conversation_history: list[dict[str, Any]]

    # ---- 意图识别 ----
    intent: Optional[IntentType]
    intent_confidence: float

    # ---- 查询改写 ----
    rewritten_queries: list[str]

    # ---- 检索结果 ----
    retrieved_chunks: list[dict[str, Any]]
    graph_context: list[dict[str, Any]]
    fused_context: list[dict[str, Any]]

    # ---- 工具调用 ----
    tool_calls: list[dict[str, Any]]
    tool_results: list[dict[str, Any]]

    # ---- 生成 ----
    response: str

    # ---- 安全 & 转人工 ----
    guardrail_flags: list[str]
    escalation_reason: Optional[EscalationReason]

    # ---- 元信息 ----
    metadata: dict[str, Any]
    current_node: str
    error: Optional[str]
