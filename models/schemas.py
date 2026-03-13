"""API Pydantic 模型 — 请求与响应 schema。"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field

from models.enums import ContentType, ProductCategory


# ---- Chat ----

class ChatRequest(BaseModel):
    """对话请求。"""

    session_id: str | None = None
    message: str
    stream: bool = False


class ChatResponse(BaseModel):
    """对话响应。"""

    session_id: str
    message: str
    intent: str | None = None
    sources: list[dict[str, Any]] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)


# ---- Knowledge ----

class UploadDocument(BaseModel):
    """单个待上传文档。"""

    title: str
    content: str
    content_type: ContentType
    metadata: dict[str, Any] = Field(default_factory=dict)


class KnowledgeUploadRequest(BaseModel):
    """知识上传请求。"""

    category: ProductCategory
    documents: list[UploadDocument]


class KnowledgeUploadResponse(BaseModel):
    """知识上传响应。"""

    status: str
    processed_count: int
    entity_count: int
    edge_count: int


# ---- Health ----

class HealthResponse(BaseModel):
    """健康检查响应。"""

    status: str
    version: str
    components: dict[str, Any] = Field(default_factory=dict)


# ---- SSE ----

class SSEEvent(BaseModel):
    """Server-Sent Event 单条事件。"""

    event: str
    data: str
