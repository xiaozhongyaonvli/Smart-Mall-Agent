"""CollectionManager — 管理 SmartMall 的 9 个 ChromaDB 集合。

命名规则: smartmall_{category}_{content_type}_v1
3 类目 x 3 内容类型 = 9 集合
"""

from __future__ import annotations

from typing import Optional

from chromadb.api import ClientAPI
from chromadb.api.models.Collection import Collection
from loguru import logger

from core.exceptions import VectorStoreError
from knowledge.vector.chroma_client import get_chroma_client
from models.enums import ContentType, ProductCategory


class CollectionManager:
    """管理 3 x 3 = 9 个 ChromaDB 集合的创建、获取、删除与统计。"""

    CATEGORIES: list[ProductCategory] = [
        ProductCategory.PHONES,
        ProductCategory.LAPTOPS,
        ProductCategory.APPLIANCES,
    ]
    CONTENT_TYPES: list[ContentType] = [
        ContentType.PRODUCT_INFO,
        ContentType.USER_REVIEW,
        ContentType.FAQ,
    ]

    def __init__(self, client: ClientAPI | None = None) -> None:
        self._client = client or get_chroma_client()
        self._cache: dict[str, Collection] = {}

    @staticmethod
    def _build_collection_name(
        category: ProductCategory,
        content_type: ContentType,
    ) -> str:
        """生成集合名称: ``smartmall_{category}_{content_type}_v1``。"""
        return f"smartmall_{category.value}_{content_type.value}_v1"

    def init_collections(self) -> None:
        """初始化全部 9 个集合（幂等操作）。"""
        for cat in self.CATEGORIES:
            for ct in self.CONTENT_TYPES:
                name = self._build_collection_name(cat, ct)
                try:
                    collection = self._client.get_or_create_collection(
                        name=name,
                        metadata={
                            "hnsw:space": "cosine",
                            "category": cat.value,
                            "content_type": ct.value,
                        },
                    )
                    self._cache[name] = collection
                    logger.debug("集合已就绪 | name={}", name)
                except Exception as exc:
                    raise VectorStoreError(
                        f"初始化集合失败 (name={name}): {exc}"
                    ) from exc

        logger.info("所有集合初始化完成 | count={}", len(self._cache))

    def get_collection(
        self,
        category: ProductCategory,
        content_type: ContentType,
    ) -> Collection:
        """获取或创建指定类目 + 内容类型的集合。"""
        name = self._build_collection_name(category, content_type)
        if name in self._cache:
            return self._cache[name]

        try:
            collection = self._client.get_or_create_collection(
                name=name,
                metadata={"hnsw:space": "cosine"},
            )
            self._cache[name] = collection
            logger.debug("获取集合 | name={} count={}", name, collection.count())
            return collection
        except Exception as exc:
            raise VectorStoreError(f"获取集合失败 (name={name}): {exc}") from exc

    def list_collections(self) -> list[str]:
        """列出所有 9 个集合的名称。"""
        return [
            self._build_collection_name(cat, ct)
            for cat in self.CATEGORIES
            for ct in self.CONTENT_TYPES
        ]

    def delete_collection(
        self,
        category: ProductCategory,
        content_type: ContentType,
    ) -> None:
        """删除指定集合。"""
        name = self._build_collection_name(category, content_type)
        try:
            self._client.delete_collection(name=name)
            self._cache.pop(name, None)
            logger.info("集合已删除 | name={}", name)
        except Exception as exc:
            raise VectorStoreError(f"删除集合失败 (name={name}): {exc}") from exc

    def get_collection_stats(self) -> dict[str, int]:
        """返回各集合文档数统计。"""
        stats: dict[str, int] = {}
        for cat in self.CATEGORIES:
            for ct in self.CONTENT_TYPES:
                name = self._build_collection_name(cat, ct)
                try:
                    collection = self.get_collection(cat, ct)
                    stats[name] = collection.count()
                except Exception:
                    stats[name] = -1
        return stats

    def get_collections_for_category(
        self,
        category: ProductCategory,
    ) -> dict[ContentType, Collection]:
        """获取指定类目下的 3 个集合。"""
        return {ct: self.get_collection(category, ct) for ct in ContentType}

    def get_collections_for_content_type(
        self,
        content_type: ContentType,
    ) -> dict[ProductCategory, Collection]:
        """获取指定内容类型在所有类目下的集合。"""
        return {cat: self.get_collection(cat, content_type) for cat in ProductCategory}

    @staticmethod
    def collection_name(
        category: ProductCategory,
        content_type: ContentType,
    ) -> str:
        """公开的集合命名辅助方法。"""
        return CollectionManager._build_collection_name(category, content_type)
