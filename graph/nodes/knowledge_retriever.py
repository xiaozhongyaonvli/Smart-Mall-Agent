"""知识检索节点 — 执行双路径混合检索。"""

from __future__ import annotations

from loguru import logger

from core.exceptions import RetrievalError
from models.enums import RetrievalPath
from models.state import AgentState


def _get_retrieval_fusion():
    """延迟导入 RetrievalFusion 以避免循环依赖。"""
    from knowledge.retrieval.fusion import RetrievalFusion
    return RetrievalFusion()


def retrieve_knowledge(state: AgentState) -> dict:
    """知识检索节点 — 使用 RetrievalFusion 执行双路径检索。

    根据 metadata 中的 retrieval_path 和 target_category 配置，
    执行向量语义检索和/或超图结构化检索，并融合结果。

    Returns
    -------
    dict
        包含 retrieved_chunks, graph_context, fused_context, current_node
    """
    rewritten_queries: list[str] = state.get("rewritten_queries", [])
    user_query: str = state.get("user_query", "")
    metadata: dict = state.get("metadata", {})

    retrieval_path_str = metadata.get("retrieval_path", RetrievalPath.SEMANTIC.value)
    target_category = metadata.get("target_category")

    # 至少需要一个查询
    queries = rewritten_queries if rewritten_queries else [user_query]

    logger.info(
        "retrieve_knowledge | queries={} path={} category={}",
        len(queries), retrieval_path_str, target_category,
    )

    try:
        retrieval_path = RetrievalPath(retrieval_path_str)
    except ValueError:
        retrieval_path = RetrievalPath.SEMANTIC

    retrieved_chunks: list[dict] = []
    graph_context: list[dict] = []
    fused_context: list[dict] = []

    try:
        fusion = _get_retrieval_fusion()

        # 构建检索参数
        retrieval_params = {
            "queries": queries,
            "retrieval_path": retrieval_path,
        }
        if target_category:
            retrieval_params["category"] = target_category

        results = fusion.retrieve(**retrieval_params)

        retrieved_chunks = results.get("chunks", [])
        graph_context = results.get("graph_context", [])
        fused_context = results.get("fused", [])

        logger.info(
            "retrieve_knowledge | chunks={} graph={} fused={}",
            len(retrieved_chunks), len(graph_context), len(fused_context),
        )

    except RetrievalError as exc:
        logger.error("检索失败: {}", exc)
        return {
            "retrieved_chunks": [],
            "graph_context": [],
            "fused_context": [],
            "current_node": "knowledge_retriever",
            "error": f"检索失败: {exc}",
        }
    except ImportError:
        # RetrievalFusion 模块尚未实现时的降级处理
        logger.warning("RetrievalFusion 模块不可用，返回空检索结果")
        return {
            "retrieved_chunks": [],
            "graph_context": [],
            "fused_context": [],
            "current_node": "knowledge_retriever",
            "error": "RetrievalFusion 模块不可用",
        }
    except Exception as exc:
        logger.error("检索未知异常: {}", exc)
        return {
            "retrieved_chunks": [],
            "graph_context": [],
            "fused_context": [],
            "current_node": "knowledge_retriever",
            "error": str(exc),
        }

    return {
        "retrieved_chunks": retrieved_chunks,
        "graph_context": graph_context,
        "fused_context": fused_context,
        "current_node": "knowledge_retriever",
    }
