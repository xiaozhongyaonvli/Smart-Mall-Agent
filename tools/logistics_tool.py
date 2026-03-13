"""物流查询工具。"""

from __future__ import annotations

from core.exceptions import ToolExecutionError
from tools.base import BaseTool, ToolRegistry
from api.mock_services import get_logistics, get_logistics_by_order


class LogisticsTool(BaseTool):
    """查询物流配送信息与运输轨迹。"""

    name = "logistics_query"
    description = "查询物流信息，支持按订单号或物流单号查询，返回承运商、配送状态和物流轨迹。"

    def validate_params(self, params: dict) -> bool:
        return bool(params.get("order_id") or params.get("tracking_number"))

    def execute(self, params: dict) -> dict:
        order_id: str | None = params.get("order_id")
        tracking_number: str | None = params.get("tracking_number")

        logistics = None
        if tracking_number:
            logistics = get_logistics(tracking_number)
        elif order_id:
            logistics = get_logistics_by_order(order_id)

        if not logistics:
            keyword = tracking_number or order_id
            return {"success": False, "error": f"未找到物流信息: {keyword}"}

        return {"success": True, "data": logistics}


# 模块加载时自动注册
ToolRegistry.register(LogisticsTool())
