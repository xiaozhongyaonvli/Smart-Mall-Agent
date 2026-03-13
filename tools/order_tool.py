"""订单查询工具。"""

from __future__ import annotations

from core.exceptions import ToolExecutionError
from tools.base import BaseTool, ToolRegistry
from api.mock_services import get_order, get_order_by_phone


class OrderTool(BaseTool):
    """根据订单号或手机号查询订单状态与详情。"""

    name = "order_query"
    description = "查询订单状态，支持按订单号或手机号查询，返回订单详情、商品列表、物流信息等。"

    def validate_params(self, params: dict) -> bool:
        return bool(params.get("order_id") or params.get("phone_number"))

    def execute(self, params: dict) -> dict:
        order_id: str | None = params.get("order_id")
        phone_number: str | None = params.get("phone_number")

        if order_id:
            order = get_order(order_id)
            if not order:
                return {"success": False, "error": f"未找到订单: {order_id}"}
            return {"success": True, "data": order}

        if phone_number:
            orders = get_order_by_phone(phone_number)
            if not orders:
                return {"success": False, "error": f"未找到手机号 {phone_number} 关联的订单"}
            return {"success": True, "data": orders, "count": len(orders)}

        raise ToolExecutionError("请提供 order_id 或 phone_number")


# 模块加载时自动注册
ToolRegistry.register(OrderTool())
