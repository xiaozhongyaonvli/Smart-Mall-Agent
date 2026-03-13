"""人工升级节点 — 生成转人工通知并设置升级原因。"""

from __future__ import annotations

from loguru import logger

from models.enums import EscalationReason, IntentType
from models.state import AgentState


def _summarize_history(history: list[dict], max_turns: int = 5) -> str:
    """生成对话历史摘要，供人工客服快速了解上下文。"""
    if not history:
        return "无历史对话"
    recent = history[-max_turns:]
    lines = []
    for turn in recent:
        role = turn.get("role", "unknown")
        content = turn.get("content", "")
        # 截断过长内容
        if len(content) > 200:
            content = content[:200] + "..."
        lines.append(f"[{role}] {content}")
    return "\n".join(lines)


def _determine_escalation_reason(state: AgentState) -> EscalationReason:
    """根据状态信息推断升级原因。"""
    user_query: str = state.get("user_query", "")
    intent: IntentType = state.get("intent", IntentType.OTHER)
    error: str | None = state.get("error")
    guardrail_flags: list[str] = state.get("guardrail_flags", [])

    # 用户显式要求转人工
    human_keywords = ["转人工", "人工客服", "真人", "找客服", "转接"]
    if any(kw in user_query for kw in human_keywords):
        return EscalationReason.EXPLICIT_REQUEST

    # 投诉场景 → 可能是愤怒客户
    if intent == IntentType.COMPLAINT:
        angry_keywords = ["投诉", "曝光", "工商", "315", "12315", "差评", "垃圾"]
        if any(kw in user_query for kw in angry_keywords):
            return EscalationReason.ANGRY_CUSTOMER

    # 系统错误导致的升级
    if error:
        return EscalationReason.REPEATED_FAILURE

    # 检索结果为空，无法回答
    fused = state.get("fused_context", [])
    retrieved = state.get("retrieved_chunks", [])
    if not fused and not retrieved:
        return EscalationReason.COMPLEX_ISSUE

    return EscalationReason.COMPLEX_ISSUE


def escalate_to_human(state: AgentState) -> dict:
    """人工升级节点 — 生成升级通知并准备转接信息。

    包含:
    - 会话 ID
    - 用户原始问题
    - 对话历史摘要
    - 升级原因

    Returns
    -------
    dict
        包含 response, escalation_reason, metadata, current_node
    """
    session_id: str = state.get("session_id", "unknown")
    user_query: str = state.get("user_query", "")
    intent: IntentType = state.get("intent", IntentType.OTHER)
    history: list[dict] = state.get("conversation_history", [])
    metadata: dict = dict(state.get("metadata", {}))

    reason = _determine_escalation_reason(state)
    history_summary = _summarize_history(history)

    logger.info(
        "escalate_to_human | session={} reason={} intent={}",
        session_id, reason.value, intent.value,
    )

    # 构建升级工单信息（存入 metadata 供下游系统使用）
    escalation_ticket = {
        "session_id": session_id,
        "user_query": user_query,
        "intent": intent.value,
        "reason": reason.value,
        "history_summary": history_summary,
        "priority": "high" if reason == EscalationReason.ANGRY_CUSTOMER else "normal",
    }
    metadata["escalation_ticket"] = escalation_ticket

    # 根据不同原因定制用户提示消息
    reason_messages = {
        EscalationReason.ANGRY_CUSTOMER: (
            "非常抱歉给您带来了不好的体验，正在为您转接专属客服，"
            "我们会尽快为您解决问题。请稍等片刻。"
        ),
        EscalationReason.EXPLICIT_REQUEST: (
            "好的，正在为您转接人工客服，请稍等片刻。"
        ),
        EscalationReason.COMPLEX_ISSUE: (
            "您的问题需要人工客服为您进一步处理，"
            "正在为您转接，请稍等片刻。"
        ),
        EscalationReason.REPEATED_FAILURE: (
            "抱歉，系统暂时无法处理您的请求，"
            "正在为您转接人工客服以确保您获得帮助。请稍等片刻。"
        ),
    }
    response = reason_messages.get(
        reason,
        "正在为您转接人工客服，请稍等片刻。",
    )

    return {
        "response": response,
        "escalation_reason": reason,
        "metadata": metadata,
        "current_node": "human_escalation",
    }
