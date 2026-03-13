"""条件路由逻辑 — LangGraph 条件边的路由函数。"""

from __future__ import annotations

from loguru import logger

from models.enums import IntentType
from models.state import AgentState

# 需要知识检索的意图集合
_KNOWLEDGE_INTENTS = {
    IntentType.PRODUCT_CONSULT,
    IntentType.COMPARISON,
    IntentType.RECOMMENDATION,
}

# 投诉中被视为高严重度的关键词
_HIGH_SEVERITY_KEYWORDS = [
    "投诉", "曝光", "工商", "315", "12315", "律师", "法院",
    "差评", "举报", "消协", "维权",
]

# 置信度阈值：低于此值时走知识检索兜底
_CONFIDENCE_THRESHOLD = 0.6


def route_after_guard_in(state: AgentState) -> str:
    """guard_rail_in 之后的路由。

    - guardrail_flags 包含 "blocked" → response_generator (生成拒绝回复)
    - 否则 → intent_classifier (正常流程)
    """
    flags: list[str] = state.get("guardrail_flags", [])

    if "blocked" in flags:
        logger.info("route_after_guard_in → response_generator (输入被拦截)")
        return "response_generator"

    logger.debug("route_after_guard_in → intent_classifier")
    return "intent_classifier"


def route_by_intent(state: AgentState) -> str:
    """意图分类之后的路由 — 核心分发逻辑。

    路由规则:
    - product_consult / comparison / recommendation → query_analyzer
    - order_query → tool_executor
    - complaint → 根据严重度选择 tool_executor 或 human_escalation
    - chitchat / other → response_generator
    - confidence < 0.6 → query_analyzer (不确定时走知识检索兜底)
    """
    intent: IntentType = state.get("intent", IntentType.OTHER)
    confidence: float = state.get("intent_confidence", 0.0)
    user_query: str = state.get("user_query", "")

    # 低置信度：走知识检索兜底（有可能回答得上）
    if confidence < _CONFIDENCE_THRESHOLD:
        logger.info(
            "route_by_intent → query_analyzer (confidence={:.2f} < {})",
            confidence, _CONFIDENCE_THRESHOLD,
        )
        return "query_analyzer"

    # 需要知识检索的意图
    if intent in _KNOWLEDGE_INTENTS:
        logger.info("route_by_intent → query_analyzer (intent={})", intent.value)
        return "query_analyzer"

    # 订单查询 → 工具
    if intent == IntentType.ORDER_QUERY:
        logger.info("route_by_intent → tool_executor (intent=order_query)")
        return "tool_executor"

    # 投诉 → 根据严重程度分流
    if intent == IntentType.COMPLAINT:
        is_severe = any(kw in user_query for kw in _HIGH_SEVERITY_KEYWORDS)
        if is_severe:
            logger.info("route_by_intent → human_escalation (严重投诉)")
            return "human_escalation"
        logger.info("route_by_intent → tool_executor (一般投诉)")
        return "tool_executor"

    # 闲聊和其他 → 直接生成回复
    logger.info("route_by_intent → response_generator (intent={})", intent.value)
    return "response_generator"


def route_after_retrieval(state: AgentState) -> str:
    """知识检索之后的路由。

    - 检索结果为空且意图需要知识 → human_escalation (无法自动回答)
    - 否则 → response_generator
    """
    intent: IntentType = state.get("intent", IntentType.OTHER)
    fused_context: list[dict] = state.get("fused_context", [])
    retrieved_chunks: list[dict] = state.get("retrieved_chunks", [])
    graph_context: list[dict] = state.get("graph_context", [])

    has_results = bool(fused_context or retrieved_chunks or graph_context)

    if not has_results and intent in _KNOWLEDGE_INTENTS:
        logger.info(
            "route_after_retrieval → human_escalation (无检索结果, intent={})",
            intent.value,
        )
        return "human_escalation"

    logger.debug("route_after_retrieval → response_generator")
    return "response_generator"
