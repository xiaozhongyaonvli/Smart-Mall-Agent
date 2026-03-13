"""工具模块 — 导出基类与注册表，并自动加载所有业务工具。"""

from tools.base import BaseTool, ToolRegistry

# 导入各工具模块以触发自动注册
import tools.order_tool  # noqa: F401
import tools.inventory_tool  # noqa: F401
import tools.product_tool  # noqa: F401
import tools.refund_tool  # noqa: F401
import tools.logistics_tool  # noqa: F401

__all__ = ["BaseTool", "ToolRegistry"]
