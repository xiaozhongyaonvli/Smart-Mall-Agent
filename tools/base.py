"""工具基类与全局注册表。"""

from __future__ import annotations

from abc import ABC, abstractmethod

from loguru import logger

from core.exceptions import ToolExecutionError


class BaseTool(ABC):
    """所有业务工具的抽象基类。"""

    name: str = ""
    description: str = ""

    @abstractmethod
    def execute(self, params: dict) -> dict:
        """执行工具逻辑，子类必须实现。

        Parameters
        ----------
        params : 工具输入参数字典

        Returns
        -------
        dict : 工具执行结果
        """

    def validate_params(self, params: dict) -> bool:
        """参数校验（子类可覆写），默认通过。"""
        return True

    def __repr__(self) -> str:
        return f"<{self.__class__.__name__} name={self.name!r}>"


class ToolRegistry:
    """全局工具注册表 — 管理所有可用工具的注册与调度。"""

    _tools: dict[str, BaseTool] = {}

    @classmethod
    def register(cls, tool: BaseTool) -> None:
        """注册一个工具实例。"""
        if not tool.name:
            raise ValueError(f"工具 {tool.__class__.__name__} 未设置 name 属性")
        logger.info("注册工具: {} ({})", tool.name, tool.description[:40] if tool.description else "")
        cls._tools[tool.name] = tool

    @classmethod
    def get_tool(cls, name: str) -> BaseTool:
        """按名称获取工具实例。"""
        tool = cls._tools.get(name)
        if tool is None:
            raise ToolExecutionError(f"工具未注册: {name}")
        return tool

    @classmethod
    def list_tools(cls) -> list[dict]:
        """返回所有已注册工具的名称与描述。"""
        return [
            {"name": t.name, "description": t.description}
            for t in cls._tools.values()
        ]

    @classmethod
    def execute_tool(cls, name: str, params: dict) -> dict:
        """执行指定工具并返回结果。"""
        tool = cls.get_tool(name)
        if not tool.validate_params(params):
            raise ToolExecutionError(f"工具 {name} 参数校验失败: {params}")
        try:
            logger.info("执行工具: {} | 参数: {}", name, params)
            result = tool.execute(params)
            logger.info("工具 {} 执行成功", name)
            return result
        except ToolExecutionError:
            raise
        except Exception as exc:
            raise ToolExecutionError(f"工具 {name} 执行异常: {exc}") from exc
