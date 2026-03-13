"""HyperEntity — 超图实体 Pydantic 模型。"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

from pydantic import BaseModel, Field

from models.enums import EntityType, ProductCategory


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class HyperEntity(BaseModel):
    """超图中的实体节点。"""

    entity_id: str = Field(default_factory=lambda: uuid4().hex)
    entity_type: EntityType
    name: str
    category: ProductCategory
    properties: dict[str, Any] = Field(default_factory=dict)
    embedding_ids: list[str] = Field(default_factory=list)
    created_at: datetime = Field(default_factory=_utcnow)
    updated_at: datetime = Field(default_factory=_utcnow)

    def to_dict(self) -> dict[str, Any]:
        """序列化为普通字典（JSON 兼容）。"""
        data = self.model_dump(mode="json")
        return data

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> HyperEntity:
        """从字典反序列化。"""
        return cls.model_validate(data)
