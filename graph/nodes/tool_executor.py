"""工具调用节点 — 根据意图选择并执行工具。"""

from __future__ import annotations

import re

from loguru import logger

from core.exceptions import ToolExecutionError
from models.enums import IntentType
from models.state import AgentState

# 意图到工具名的映射
_INTENT_TOOL_MAP: dict[IntentType, list[str]] = {
    IntentType.ORDER_QUERY: ["order_query"],
    IntentType.COMPLAINT: ["refund", "order_query"],
}

# 订单号正则 (示例格式: SO202501010001, ORD-20250101-0001, 纯数字等)
_ORDER_ID_PATTERN = re.compile(
    r"(?:订单号?|单号|编号|order)[：:\s]*([A-Za-z]*\d[\w-]{5,20})"
    r"|([A-Z]{2,4}[-]?\d{8,}[-]?\d{2,})",
    re.UNICODE,
)

# 退款关键词
_REFUND_KEYWORDS = re.compile(r"(退款|退货|退钱|换货|退换)", re.UNICODE)


def _extract_order_id(query: str) -> str | None:
    """从用户查询中提取订单号。"""
    match = _ORDER_ID_PATTERN.search(query)
    if match:
        return match.group(1) or match.group(2)
    return None


def _get_tool_registry():
    """延迟导入 ToolRegistry。"""
    from tools.base import ToolRegistry
    return ToolRegistry


def execute_tools(state: AgentState) -> dict:
    """工具调用节点 — 根据意图选择并执行相应工具。

    工具选择逻辑:
    - order_query → OrderTool (查询订单状态)
    - complaint + 退款关键词 → RefundTool
    - complaint (其他) → OrderTool (查询订单以辅助处理)

    Returns
    -------
    dict
        包含 tool_calls, tool_results, current_node
    """
    intent: IntentType = state.get("intent", IntentType.OTHER)
    user_query: str = state.get("user_query", "")

    tool_calls: list[dict] = []
    tool_results: list[dict] = []

    logger.info("execute_tools | intent={} query={}...", intent.value, user_query[:60])

    # 确定需要执行的工具列表
    tool_names = _INTENT_TOOL_MAP.get(intent, [])
    if not tool_names:
        logger.info("execute_tools | 当前意图 {} 无需工具调用", intent.value)
        return {
            "tool_calls": [],
            "tool_results": [],
            "current_node": "tool_executor",
        }

    # 解析通用参数
    order_id = _extract_order_id(user_query)

    # 投诉场景：判断是否涉及退款
    if intent == IntentType.COMPLAINT:
        if _REFUND_KEYWORDS.search(user_query):
            tool_names = ["refund"]
        else:
            tool_names = ["order_query"]

    try:
        registry = _get_tool_registry()

        for tool_name in tool_names:
            # 构建工具调用参数
            params: dict = {"user_query": user_query}
            if order_id:
                params["order_id"] = order_id

            tool_call_record = {
                "tool_name": tool_name,
                "params": params,
            }
            tool_calls.append(tool_call_record)

            try:
                tool = registry.get_tool(tool_name)
                result = tool.execute(**params)
                tool_results.append({
                    "tool_name": tool_name,
                    "status": "success",
                    "data": result,
                })
                logger.info("execute_tools | tool={} 执行成功", tool_name)
            except ToolExecutionError as exc:
                tool_results.append({
                    "tool_name": tool_name,
                    "status": "error",
                    "error": str(exc),
                })
                logger.error("工具 {} 执行失败: {}", tool_name, exc)
            except KeyError:
                tool_results.append({
                    "tool_name": tool_name,
                    "status": "error",
                    "error": f"工具 {tool_name} 未注册",
                })
                logger.error("工具 {} 未注册", tool_name)

    except ImportError:
        logger.warning("ToolRegistry 模块不可用")
        tool_results.append({
            "tool_name": "system",
            "status": "error",
            "error": "工具系统不可用",
        })
    except Exception as exc:
        logger.error("工具调用未知异常: {}", exc)
        tool_results.append({
            "tool_name": "system",
            "status": "error",
            "error": str(exc),
        })

    return {
        "tool_calls": tool_calls,
        "tool_results": tool_results,
        "current_node": "tool_executor",
    }
