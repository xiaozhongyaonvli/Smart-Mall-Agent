"""HyperEdge — 超图超边 Pydantic 模型。"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

from pydantic import BaseModel, Field, model_validator

from models.enums import EdgeType


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class HyperEdge(BaseModel):
    """超图中的超边，连接 >= 2 个实体（N-ary 关系）。"""

    edge_id: str = Field(default_factory=lambda: uuid4().hex)
    edge_type: EdgeType
    participant_ids: list[str]
    weight: float = 1.0
    properties: dict[str, Any] = Field(default_factory=dict)
    source_chunk_id: str | None = None
    created_at: datetime = Field(default_factory=_utcnow)

    @model_validator(mode="after")
    def _validate_participants(self) -> "HyperEdge":
        if len(self.participant_ids) < 2:
            raise ValueError(
                f"超边至少需要 2 个参与实体，当前只有 {len(self.participant_ids)} 个"
            )
        return self

    def to_dict(self) -> dict[str, Any]:
        """序列化为普通字典（JSON 兼容）。"""
        return self.model_dump(mode="json")

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> HyperEdge:
        """从字典反序列化。"""
        return cls.model_validate(data)
