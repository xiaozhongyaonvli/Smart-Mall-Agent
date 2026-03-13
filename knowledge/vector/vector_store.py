"""VectorStore — 向量 CRUD + 语义检索统一封装。

封装 CollectionManager + Embeddings，提供单集合 / 跨类型 / 跨类目检索。
"""

from __future__ import annotations

from typing import Any, Optional
from uuid import uuid4

from chromadb.api.models.Collection import Collection
from loguru import logger

from config import settings
from core.exceptions import VectorStoreError
from knowledge.vector.collection_manager import CollectionManager
from models.enums import ContentType, ProductCategory


class VectorStore:
    """封装 ChromaDB 的向量存储操作：增删改查 + 语义检索。"""

    def __init__(self, collection_manager: CollectionManager | None = None) -> None:
        self._cm = collection_manager or CollectionManager()

    # ------------------------------------------------------------------ #
    #                        写入                                          #
    # ------------------------------------------------------------------ #

    def add_documents(
        self,
        category: ProductCategory,
        content_type: ContentType,
        documents: list[str],
        metadatas: list[dict[str, Any]] | None = None,
        ids: list[str] | None = None,
        embeddings: list[list[float]] | None = None,
    ) -> list[str]:
        """批量写入文档到指定集合。

        Parameters
        ----------
        documents : 文本列表
        metadatas : 元数据列表（与 documents 等长）
        ids : 自定义 ID 列表，默认自动生成
        embeddings : 预计算的向量，默认由 ChromaDB 内部 embedding function 生成

        Returns
        -------
        list[str]  写入的文档 ID 列表
        """
        collection = self._cm.get_collection(category, content_type)
        doc_ids = ids or [uuid4().hex for _ in documents]
        metadatas = metadatas or [{} for _ in documents]

        # 注入 category 和 content_type 便于后续过滤
        for meta in metadatas:
            meta.setdefault("category", category.value)
            meta.setdefault("content_type", content_type.value)

        try:
            add_kwargs: dict[str, Any] = {
                "ids": doc_ids,
                "documents": documents,
                "metadatas": metadatas,
            }
            if embeddings is not None:
                add_kwargs["embeddings"] = embeddings

            collection.add(**add_kwargs)
            logger.info(
                "写入 {} 条文档到 {} (总计 {})",
                len(documents),
                collection.name,
                collection.count(),
            )
        except Exception as exc:
            raise VectorStoreError(f"写入向量失败: {exc}") from exc

        return doc_ids

    def upsert_documents(
        self,
        category: ProductCategory,
        content_type: ContentType,
        documents: list[str],
        metadatas: list[dict[str, Any]] | None = None,
        ids: list[str] | None = None,
        embeddings: list[list[float]] | None = None,
    ) -> list[str]:
        """批量 upsert 文档。"""
        collection = self._cm.get_collection(category, content_type)
        doc_ids = ids or [uuid4().hex for _ in documents]
        metadatas = metadatas or [{} for _ in documents]

        try:
            upsert_kwargs: dict[str, Any] = {
                "ids": doc_ids,
                "documents": documents,
                "metadatas": metadatas,
            }
            if embeddings is not None:
                upsert_kwargs["embeddings"] = embeddings

            collection.upsert(**upsert_kwargs)
            logger.info("Upsert {} 条文档到 {}", len(documents), collection.name)
        except Exception as exc:
            raise VectorStoreError(f"Upsert 向量失败: {exc}") from exc

        return doc_ids

    # ------------------------------------------------------------------ #
    #                        检索                                          #
    # ------------------------------------------------------------------ #

    def search(
        self,
        category: ProductCategory,
        content_type: ContentType,
        query: str,
        top_k: int = 10,
        where: dict[str, Any] | None = None,
        where_document: dict[str, Any] | None = None,
    ) -> list[dict[str, Any]]:
        """单集合向量检索。

        Returns
        -------
        list[dict]
            每个元素: {"id", "content", "metadata", "distance"}
        """
        collection = self._cm.get_collection(category, content_type)

        # 空集合直接返回
        if collection.count() == 0:
            return []

        try:
            query_kwargs: dict[str, Any] = {
                "query_texts": [query],
                "n_results": min(top_k, collection.count()),
                "include": ["documents", "metadatas", "distances"],
            }
            if where:
                query_kwargs["where"] = where
            if where_document:
                query_kwargs["where_document"] = where_document

            raw = collection.query(**query_kwargs)
        except Exception as exc:
            raise VectorStoreError(f"检索失败: {exc}") from exc

        return self._format_results(raw, collection.name)

    def search_across_types(
        self,
        category: ProductCategory,
        query: str,
        content_types: list[ContentType] | None = None,
        top_k: int = 10,
    ) -> list[dict[str, Any]]:
        """跨内容类型检索（同一类目下）。"""
        types = content_types or list(ContentType)
        all_results: list[dict[str, Any]] = []

        for ct in types:
            try:
                results = self.search(category, ct, query, top_k=top_k)
                all_results.extend(results)
            except VectorStoreError:
                logger.warning("查询集合失败 | category={} type={}", category.value, ct.value)

        all_results.sort(key=lambda x: x.get("distance", float("inf")))
        return all_results[:top_k]

    def search_across_categories(
        self,
        query: str,
        categories: list[ProductCategory] | None = None,
        content_types: list[ContentType] | None = None,
        top_k: int = 10,
    ) -> list[dict[str, Any]]:
        """跨类目跨类型全局检索。"""
        cats = categories or list(ProductCategory)
        all_results: list[dict[str, Any]] = []

        for cat in cats:
            results = self.search_across_types(cat, query, content_types, top_k=top_k)
            all_results.extend(results)

        all_results.sort(key=lambda x: x.get("distance", float("inf")))
        return all_results[:top_k]

    # 保持向后兼容的 query 接口
    def query(
        self,
        category: ProductCategory,
        content_type: ContentType,
        query_texts: list[str],
        n_results: int = 10,
        where: dict[str, Any] | None = None,
        query_embeddings: list[list[float]] | None = None,
    ) -> list[dict[str, Any]]:
        """语义检索（底层 ChromaDB 接口），返回按相关度排序的结果。

        Returns
        -------
        list[dict]
            每个元素: {"id", "document", "metadata", "distance", "collection"}
        """
        collection = self._cm.get_collection(category, content_type)

        if collection.count() == 0:
            return []

        try:
            query_kwargs: dict[str, Any] = {
                "n_results": min(n_results, collection.count()),
                "include": ["documents", "metadatas", "distances"],
            }
            if query_embeddings is not None:
                query_kwargs["query_embeddings"] = query_embeddings
            else:
                query_kwargs["query_texts"] = query_texts
            if where:
                query_kwargs["where"] = where

            raw = collection.query(**query_kwargs)
        except Exception as exc:
            raise VectorStoreError(f"向量查询失败: {exc}") from exc

        results: list[dict[str, Any]] = []
        for i in range(len(raw["ids"])):
            for j in range(len(raw["ids"][i])):
                results.append({
                    "id": raw["ids"][i][j],
                    "document": raw["documents"][i][j] if raw["documents"] else "",
                    "metadata": raw["metadatas"][i][j] if raw["metadatas"] else {},
                    "distance": raw["distances"][i][j] if raw["distances"] else 0.0,
                    "collection": collection.name,
                })
        return results

    def query_across_collections(
        self,
        query_texts: list[str],
        categories: list[ProductCategory] | None = None,
        content_types: list[ContentType] | None = None,
        n_results: int = 10,
        query_embeddings: list[list[float]] | None = None,
    ) -> list[dict[str, Any]]:
        """跨多个集合检索并合并结果。"""
        target_categories = categories or list(ProductCategory)
        target_content_types = content_types or list(ContentType)
        all_results: list[dict[str, Any]] = []

        for cat in target_categories:
            for ct in target_content_types:
                try:
                    results = self.query(
                        category=cat,
                        content_type=ct,
                        query_texts=query_texts,
                        n_results=n_results,
                        query_embeddings=query_embeddings,
                    )
                    all_results.extend(results)
                except VectorStoreError:
                    logger.warning("查询集合失败: {}_{}", cat.value, ct.value)

        all_results.sort(key=lambda x: x.get("distance", float("inf")))
        return all_results[:n_results]

    # ------------------------------------------------------------------ #
    #                        文档管理                                      #
    # ------------------------------------------------------------------ #

    def delete_documents(
        self,
        category: ProductCategory,
        content_type: ContentType,
        ids: list[str],
    ) -> None:
        """按 ID 删除文档。"""
        collection = self._cm.get_collection(category, content_type)
        try:
            collection.delete(ids=ids)
            logger.info("从 {} 删除 {} 条文档", collection.name, len(ids))
        except Exception as exc:
            raise VectorStoreError(f"删除文档失败: {exc}") from exc

    def update_documents(
        self,
        category: ProductCategory,
        content_type: ContentType,
        ids: list[str],
        documents: list[str] | None = None,
        metadatas: list[dict[str, Any]] | None = None,
        embeddings: list[list[float]] | None = None,
    ) -> None:
        """更新已有文档的内容和/或元数据。"""
        collection = self._cm.get_collection(category, content_type)

        update_kwargs: dict[str, Any] = {"ids": ids}
        if documents is not None:
            update_kwargs["documents"] = documents
        if metadatas is not None:
            update_kwargs["metadatas"] = metadatas
        if embeddings is not None:
            update_kwargs["embeddings"] = embeddings

        try:
            collection.update(**update_kwargs)
            logger.info(
                "更新 {} 条文档于 {}",
                len(ids),
                collection.name,
            )
        except Exception as exc:
            raise VectorStoreError(f"更新文档失败: {exc}") from exc

    def get_document(
        self,
        category: ProductCategory,
        content_type: ContentType,
        doc_id: str,
    ) -> dict[str, Any] | None:
        """按 ID 获取单个文档。"""
        collection = self._cm.get_collection(category, content_type)
        try:
            raw = collection.get(ids=[doc_id], include=["documents", "metadatas"])
        except Exception as exc:
            raise VectorStoreError(f"获取文档失败: {exc}") from exc

        if not raw["ids"]:
            return None

        return {
            "id": raw["ids"][0],
            "content": raw["documents"][0] if raw["documents"] else "",
            "metadata": raw["metadatas"][0] if raw["metadatas"] else {},
        }

    def get_documents(
        self,
        category: ProductCategory,
        content_type: ContentType,
        ids: list[str],
    ) -> list[dict[str, Any]]:
        """按 ID 批量获取文档。"""
        collection = self._cm.get_collection(category, content_type)
        try:
            raw = collection.get(ids=ids, include=["documents", "metadatas"])
        except Exception as exc:
            raise VectorStoreError(f"获取文档失败: {exc}") from exc

        results: list[dict[str, Any]] = []
        for i, doc_id in enumerate(raw["ids"]):
            results.append({
                "id": doc_id,
                "document": raw["documents"][i] if raw["documents"] else "",
                "metadata": raw["metadatas"][i] if raw["metadatas"] else {},
            })
        return results

    def stats(self) -> dict[str, int]:
        """返回各集合文档数量。"""
        return self._cm.get_collection_stats()

    # ------------------------------------------------------------------ #
    #                        内部工具                                      #
    # ------------------------------------------------------------------ #

    @staticmethod
    def _format_results(raw: dict, collection_name: str = "") -> list[dict[str, Any]]:
        """将 ChromaDB 查询结果转换为统一格式。"""
        results: list[dict[str, Any]] = []
        if not raw or not raw.get("ids"):
            return results

        ids_list = raw["ids"][0] if raw["ids"] else []
        docs_list = raw["documents"][0] if raw.get("documents") else []
        metas_list = raw["metadatas"][0] if raw.get("metadatas") else []
        dists_list = raw["distances"][0] if raw.get("distances") else []

        for i, doc_id in enumerate(ids_list):
            results.append({
                "id": doc_id,
                "content": docs_list[i] if i < len(docs_list) else "",
                "metadata": metas_list[i] if i < len(metas_list) else {},
                "distance": dists_list[i] if i < len(dists_list) else None,
                "collection": collection_name,
            })

        return results
