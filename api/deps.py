"""依赖注入 — 缓存 workflow / IndexBuilder / KnowledgeScheduler 实例。"""

from __future__ import annotations

from functools import lru_cache

from loguru import logger


@lru_cache(maxsize=1)
def get_workflow():
    """获取编译后的 LangGraph 工作流（单例缓存）。"""
    from graph.workflow import build_workflow

    logger.info("初始化 LangGraph 工作流")
    return build_workflow()


@lru_cache(maxsize=1)
def get_index_builder():
    """获取 IndexBuilder 实例（单例缓存）。"""
    from knowledge.pipeline.index_builder import IndexBuilder

    logger.info("初始化 IndexBuilder")
    return IndexBuilder()


@lru_cache(maxsize=1)
def get_scheduler():
    """获取 KnowledgeScheduler 实例（单例缓存）。"""
    from knowledge.pipeline.scheduler import KnowledgeScheduler

    logger.info("初始化 KnowledgeScheduler")
    return KnowledgeScheduler()
