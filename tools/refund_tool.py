"""退款申请工具。"""

from __future__ import annotations

from core.exceptions import ToolExecutionError
from tools.base import BaseTool, ToolRegistry
from api.mock_services import create_refund, get_order


class RefundTool(BaseTool):
    """发起订单退款申请。"""

    name = "refund_request"
    description = "发起退款申请，支持全额/部分退款，返回退款单号、预计退款时间和退款金额。"

    def validate_params(self, params: dict) -> bool:
        return bool(params.get("order_id") and params.get("reason"))

    def execute(self, params: dict) -> dict:
        order_id: str = params.get("order_id", "")
        reason: str = params.get("reason", "")
        refund_type: str = params.get("refund_type", "full")

        if not order_id:
            raise ToolExecutionError("缺少必要参数: order_id")
        if not reason:
            raise ToolExecutionError("缺少必要参数: reason (退款原因)")

        # 校验退款类型
        if refund_type not in ("full", "partial"):
            refund_type = "full"

        # 检查订单是否存在
        order = get_order(order_id)
        if not order:
            return {"success": False, "error": f"未找到订单: {order_id}"}

        # 检查订单状态是否允许退款
        non_refundable = {"已取消", "已退款"}
        if order.get("status") in non_refundable:
            return {
                "success": False,
                "error": f"订单 {order_id} 当前状态为「{order['status']}」，不支持退款",
            }

        result = create_refund(order_id, reason, refund_type)
        if not result:
            return {"success": False, "error": f"退款申请创建失败，订单: {order_id}"}

        return {"success": True, "data": result}


# 模块加载时自动注册
ToolRegistry.register(RefundTool())
