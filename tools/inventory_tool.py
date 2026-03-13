"""库存查询工具。"""

from __future__ import annotations

from core.exceptions import ToolExecutionError
from tools.base import BaseTool, ToolRegistry
from api.mock_services import get_inventory, get_inventory_by_name


class InventoryTool(BaseTool):
    """查询商品实时库存信息，支持按商品 ID 或名称查询。"""

    name = "inventory_query"
    description = "查询商品库存，支持按商品ID或名称查询，返回总库存、可用库存及各门店库存分布。"

    def validate_params(self, params: dict) -> bool:
        return bool(params.get("product_id") or params.get("product_name"))

    def execute(self, params: dict) -> dict:
        product_id: str | None = params.get("product_id")
        product_name: str | None = params.get("product_name")
        store_id: str | None = params.get("store_id")

        inventory = None
        if product_id:
            inventory = get_inventory(product_id)
        elif product_name:
            inventory = get_inventory_by_name(product_name)

        if not inventory:
            keyword = product_id or product_name
            return {"success": False, "error": f"未找到商品库存信息: {keyword}"}

        result = dict(inventory)

        # 按门店筛选
        if store_id and result.get("stores"):
            filtered = [s for s in result["stores"] if s["store_id"] == store_id]
            if not filtered:
                return {"success": False, "error": f"门店 {store_id} 无该商品库存信息"}
            result["stores"] = filtered

        return {"success": True, "data": result}


# 模块加载时自动注册
ToolRegistry.register(InventoryTool())
