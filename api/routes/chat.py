"""聊天接口 — 同步对话、SSE 流式对话、会话历史。"""

from __future__ import annotations

import uuid
from collections import defaultdict
from typing import Any

from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse
from loguru import logger

from models.schemas import ChatRequest, ChatResponse, SSEEvent

router = APIRouter(prefix="/api/v1/chat", tags=["chat"])

# 内存存储会话历史: session_id -> list[dict]
_session_store: dict[str, list[dict[str, Any]]] = defaultdict(list)


@router.post("", response_model=ChatResponse)
async def chat(request: ChatRequest) -> ChatResponse:
    """同步聊天接口。"""
    session_id = request.session_id or str(uuid.uuid4())

    # 记录用户消息
    _session_store[session_id].append(
        {"role": "user", "content": request.message}
    )

    try:
        from graph.workflow import run_workflow

        state = await run_workflow(
            user_query=request.message,
            session_id=session_id,
            conversation_history=_session_store[session_id],
        )

        response_text = state.get("response", "抱歉，我暂时无法回答您的问题。")
        intent = state.get("intent")
        sources = state.get("fused_context", [])
        metadata = state.get("metadata", {})

    except Exception as exc:
        logger.error("工作流执行失败: {}", exc)
        response_text = "抱歉，系统遇到了问题，请稍后再试。"
        intent = None
        sources = []
        metadata = {"error": str(exc)}

    # 记录助手回复
    _session_store[session_id].append(
        {"role": "assistant", "content": response_text}
    )

    return ChatResponse(
        session_id=session_id,
        message=response_text,
        intent=intent.value if intent else None,
        sources=sources[:3],
        metadata=metadata,
    )


@router.post("/stream")
async def chat_stream(request: ChatRequest) -> StreamingResponse:
    """SSE 流式聊天接口。"""
    session_id = request.session_id or str(uuid.uuid4())

    _session_store[session_id].append(
        {"role": "user", "content": request.message}
    )

    async def event_generator():
        full_response = ""
        try:
            from graph.workflow import stream_workflow

            async for event in stream_workflow(
                user_query=request.message,
                session_id=session_id,
                conversation_history=_session_store[session_id],
            ):
                event_type = event.get("event", "token")
                data = event.get("data", "")

                if event_type == "token":
                    full_response += data
                    yield f"event: token\ndata: {data}\n\n"
                elif event_type == "done":
                    yield f"event: done\ndata: {data}\n\n"
                elif event_type == "error":
                    yield f"event: error\ndata: {data}\n\n"
                else:
                    yield f"event: {event_type}\ndata: {data}\n\n"

        except Exception as exc:
            logger.error("流式工作流异常: {}", exc)
            full_response = "抱歉，系统遇到了问题，请稍后再试。"
            yield f"event: error\ndata: {full_response}\n\n"

        # 记录完整助手回复
        if full_response:
            _session_store[session_id].append(
                {"role": "assistant", "content": full_response}
            )

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.get("/history/{session_id}")
async def get_history(session_id: str) -> dict:
    """获取指定会话的聊天历史。"""
    if session_id not in _session_store:
        raise HTTPException(status_code=404, detail=f"会话 {session_id} 不存在")

    messages = _session_store[session_id]
    return {
        "session_id": session_id,
        "messages": messages,
        "count": len(messages),
    }
