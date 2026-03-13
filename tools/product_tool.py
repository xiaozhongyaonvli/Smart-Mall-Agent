"""商品信息查询工具。"""

from __future__ import annotations

from core.exceptions import ToolExecutionError
from tools.base import BaseTool, ToolRegistry
from api.mock_services import get_product, get_product_by_name


class ProductTool(BaseTool):
    """查询商品详细信息，包括规格、特性、价格等。"""

    name = "product_info"
    description = "查询商品详情，支持按商品ID或名称查询，返回商品规格、特性、价格、评分、库存状态等。"

    def validate_params(self, params: dict) -> bool:
        return bool(params.get("product_id") or params.get("product_name"))

    def execute(self, params: dict) -> dict:
        product_id: str | None = params.get("product_id")
        product_name: str | None = params.get("product_name")

        product = None
        if product_id:
            product = get_product(product_id)
        elif product_name:
            product = get_product_by_name(product_name)

        if not product:
            keyword = product_id or product_name
            return {"success": False, "error": f"未找到商品: {keyword}"}

        return {"success": True, "data": product}


# 模块加载时自动注册
ToolRegistry.register(ProductTool())
