"""StateGraph 编排 — 构建并编译 LangGraph 工作流。"""

from __future__ import annotations

import uuid
from typing import AsyncGenerator

from langgraph.graph import END, StateGraph
from loguru import logger

from models.state import AgentState
from graph.nodes.guard_rail import guard_rail_in, guard_rail_out
from graph.nodes.intent_classifier import classify_intent
from graph.nodes.query_analyzer import analyze_query
from graph.nodes.knowledge_retriever import retrieve_knowledge
from graph.nodes.tool_executor import execute_tools
from graph.nodes.response_generator import generate_response
from graph.nodes.human_escalation import escalate_to_human
from graph.edges.routing import (
    route_after_guard_in,
    route_by_intent,
    route_after_retrieval,
)


def build_workflow():
    """构建并编译 LangGraph 工作流。

    工作流拓扑:
        guard_rail_in
          ├─(blocked)─→ response_generator → guard_rail_out → END
          └─(ok)─→ intent_classifier
                    ├─(knowledge)─→ query_analyzer → knowledge_retriever
                    │                                  ├─(has_results)─→ response_generator
                    │                                  └─(empty)─→ human_escalation → END
                    ├─(tool)─→ tool_executor → response_generator
                    ├─(escalation)─→ human_escalation → END
                    └─(direct)─→ response_generator → guard_rail_out → END

    Returns
    -------
    CompiledGraph
        可直接 invoke / stream 的编译后工作流图
    """
    workflow = StateGraph(AgentState)

    # ---- 添加节点 ----
    workflow.add_node("guard_rail_in", guard_rail_in)
    workflow.add_node("intent_classifier", classify_intent)
    workflow.add_node("query_analyzer", analyze_query)
    workflow.add_node("knowledge_retriever", retrieve_knowledge)
    workflow.add_node("tool_executor", execute_tools)
    workflow.add_node("response_generator", generate_response)
    workflow.add_node("guard_rail_out", guard_rail_out)
    workflow.add_node("human_escalation", escalate_to_human)

    # ---- 设置入口 ----
    workflow.set_entry_point("guard_rail_in")

    # ---- 条件边: guard_rail_in ----
    workflow.add_conditional_edges(
        "guard_rail_in",
        route_after_guard_in,
        {
            "intent_classifier": "intent_classifier",
            "response_generator": "response_generator",
        },
    )

    # ---- 条件边: intent_classifier ----
    workflow.add_conditional_edges(
        "intent_classifier",
        route_by_intent,
        {
            "query_analyzer": "query_analyzer",
            "tool_executor": "tool_executor",
            "human_escalation": "human_escalation",
            "response_generator": "response_generator",
        },
    )

    # ---- 普通边: query_analyzer → knowledge_retriever ----
    workflow.add_edge("query_analyzer", "knowledge_retriever")

    # ---- 条件边: knowledge_retriever ----
    workflow.add_conditional_edges(
        "knowledge_retriever",
        route_after_retrieval,
        {
            "response_generator": "response_generator",
            "human_escalation": "human_escalation",
        },
    )

    # ---- 普通边: tool_executor → response_generator ----
    workflow.add_edge("tool_executor", "response_generator")

    # ---- 普通边: human_escalation → END ----
    workflow.add_edge("human_escalation", END)

    # ---- 普通边: response_generator → guard_rail_out ----
    workflow.add_edge("response_generator", "guard_rail_out")

    # ---- 普通边: guard_rail_out → END ----
    workflow.add_edge("guard_rail_out", END)

    # ---- 编译 ----
    compiled = workflow.compile()
    logger.info("LangGraph 工作流编译完成")
    return compiled


# ---- 便捷运行函数 ----


def run_workflow(
    query: str,
    session_id: str | None = None,
    history: list[dict] | None = None,
) -> AgentState:
    """同步运行工作流的便捷函数。

    Parameters
    ----------
    query : 用户查询文本
    session_id : 会话 ID，不提供则自动生成
    history : 对话历史列表

    Returns
    -------
    AgentState
        工作流执行完毕后的最终状态
    """
    if session_id is None:
        session_id = str(uuid.uuid4())

    initial_state: AgentState = {
        "session_id": session_id,
        "user_query": query,
        "conversation_history": history or [],
        "intent": None,
        "intent_confidence": 0.0,
        "rewritten_queries": [],
        "retrieved_chunks": [],
        "graph_context": [],
        "fused_context": [],
        "tool_calls": [],
        "tool_results": [],
        "response": "",
        "guardrail_flags": [],
        "escalation_reason": None,
        "metadata": {},
        "current_node": "",
        "error": None,
    }

    app = build_workflow()

    logger.info("run_workflow | session={} query={}...", session_id, query[:60])
    final_state = app.invoke(initial_state)
    logger.info(
        "run_workflow | 完成 session={} final_node={}",
        session_id, final_state.get("current_node"),
    )

    return final_state


async def stream_workflow(
    query: str,
    session_id: str,
    history: list[dict] | None = None,
) -> AsyncGenerator[dict, None]:
    """异步流式运行工作流，用于 SSE 推送。

    每经过一个节点就 yield 一个包含当前状态快照的 dict，
    前端可据此实时展示处理进度和最终回复。

    Parameters
    ----------
    query : 用户查询文本
    session_id : 会话 ID
    history : 对话历史列表

    Yields
    ------
    dict
        每个节点执行后的状态增量，格式:
        {"node": str, "state": dict, "done": bool}
    """
    initial_state: AgentState = {
        "session_id": session_id,
        "user_query": query,
        "conversation_history": history or [],
        "intent": None,
        "intent_confidence": 0.0,
        "rewritten_queries": [],
        "retrieved_chunks": [],
        "graph_context": [],
        "fused_context": [],
        "tool_calls": [],
        "tool_results": [],
        "response": "",
        "guardrail_flags": [],
        "escalation_reason": None,
        "metadata": {},
        "current_node": "",
        "error": None,
    }

    app = build_workflow()

    logger.info("stream_workflow | session={} query={}...", session_id, query[:60])

    async for event in app.astream(initial_state):
        # langgraph astream 产出的 event 格式为 {node_name: state_update}
        for node_name, state_update in event.items():
            current_node = state_update.get("current_node", node_name)
            logger.debug("stream_workflow | node={}", current_node)

            yield {
                "node": current_node,
                "state": state_update,
                "done": False,
            }

    # 流结束标记
    yield {
        "node": "__end__",
        "state": {},
        "done": True,
    }

    logger.info("stream_workflow | session={} 流式完成", session_id)
