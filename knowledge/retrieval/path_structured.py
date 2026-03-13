"""路径1: 结构化检索 — 实体锚定 → 超边扩展 → 语义过滤 → 子图收集。"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from loguru import logger

from config import settings
from core.embeddings import get_embeddings
from core.exceptions import EntityNotFoundError, RetrievalError
from knowledge.hypergraph.graph_store import HyperGraphStore
from knowledge.hypergraph.traversal import HyperGraphTraversal
from knowledge.vector.vector_store import VectorStore
from models.entities import HyperEntity
from models.enums import ContentType, EntityType, ProductCategory, RetrievalPath
from models.hyperedges import HyperEdge


@dataclass
class RetrievedChunk:
    """检索返回的知识片段。"""

    content: str = ""
    score: float = 0.0
    source: str = ""
    metadata: dict[str, Any] = field(default_factory=dict)
    retrieval_path: str = RetrievalPath.STRUCTURED.value


class StructuredRetrievalPath:
    """路径1: 基于超图的结构化检索。

    流程: 实体锚定(向量检索定位) → 超边扩展(图遍历) → 语义过滤(重排) → 子图收集
    """

    def __init__(
        self,
        graph_store: HyperGraphStore | None = None,
        traversal: HyperGraphTraversal | None = None,
        vector_store: VectorStore | None = None,
    ):
        self.graph_store = graph_store or HyperGraphStore()
        self.traversal = traversal or HyperGraphTraversal(self.graph_store)
        self.vector_store = vector_store or VectorStore()

    async def retrieve(
        self,
        query: str,
        category: ProductCategory,
        top_k: int | None = None,
    ) -> list[RetrievedChunk]:
        """执行结构化检索的完整流程。"""
        top_k = top_k or settings.top_k

        try:
            # 1. 实体锚定 — 向量检索找到与查询最相关的实体
            anchor_entities = self._anchor_entities(query, category)
            if not anchor_entities:
                logger.debug("结构化检索: 未找到锚点实体 (query={})", query[:50])
                return []

            # 2. 超边扩展 — 从锚点实体出发进行图遍历
            subgraph = self._expand_via_edges(anchor_entities, max_hops=2)

            # 3. 收集上下文
            context_chunks = self._collect_context(
                subgraph.get("entities", []),
                subgraph.get("edges", []),
            )

            # 4. 语义过滤 — 对收集的上下文进行语义重排
            filtered = await self._semantic_filter(context_chunks, query, top_k)

            logger.info(
                "结构化检索完成 | 锚点={} 子图实体={} 返回={}",
                len(anchor_entities),
                len(subgraph.get("entities", [])),
                len(filtered),
            )
            return filtered

        except RetrievalError:
            raise
        except Exception as exc:
            raise RetrievalError(f"结构化检索失败: {exc}") from exc

    def _anchor_entities(
        self,
        query: str,
        category: ProductCategory,
    ) -> list[HyperEntity]:
        """通过向量检索定位与查询最相关的锚点实体。"""
        # 在 product_info 集合中搜索与 query 最相关的 chunk
        results = self.vector_store.query(
            category=category,
            content_type=ContentType.PRODUCT_INFO,
            query_texts=[query],
            n_results=5,
        )

        # 从检索到的文本中提取实体名
        result_text = " ".join(r.get("document", "") for r in results) if results else query

        # 从图存储中匹配实体
        all_entities = self.graph_store.get_entities_by_type(
            EntityType.PRODUCT, category=category
        )

        anchor_entities: list[HyperEntity] = []
        for entity in all_entities:
            if entity.name.lower() in result_text.lower():
                anchor_entities.append(entity)

        # 如果没有精确匹配，取前几个实体作为候选
        if not anchor_entities and all_entities:
            anchor_entities = all_entities[:3]

        return anchor_entities[:5]

    def _expand_via_edges(
        self,
        entities: list[HyperEntity],
        max_hops: int = 2,
    ) -> dict[str, list]:
        """从锚点实体出发，通过超图遍历扩展子图。"""
        all_entities: dict[str, HyperEntity] = {}
        all_edges: list[HyperEdge] = []

        for entity in entities:
            all_entities[entity.entity_id] = entity

            # BFS 扩展邻居
            try:
                bfs_result = self.traversal.bfs(
                    start_entity_id=entity.entity_id,
                    max_depth=max_hops,
                )
                for neighbor_entity, _depth in bfs_result:
                    all_entities[neighbor_entity.entity_id] = neighbor_entity
            except Exception as exc:
                logger.warning("BFS 扩展失败: {}", exc)

            # 获取相关超边
            try:
                entity_edges = self.graph_store.get_entity_edges(entity.entity_id)
                all_edges.extend(entity_edges)
            except EntityNotFoundError:
                pass

        # 去重超边
        seen_edge_ids: set[str] = set()
        unique_edges: list[HyperEdge] = []
        for edge in all_edges:
            if edge.edge_id not in seen_edge_ids:
                seen_edge_ids.add(edge.edge_id)
                unique_edges.append(edge)

        return {
            "entities": list(all_entities.values()),
            "edges": unique_edges,
        }

    async def _semantic_filter(
        self,
        chunks: list[RetrievedChunk],
        query: str,
        top_k: int,
    ) -> list[RetrievedChunk]:
        """对收集的上下文使用 embedding 相似度进行语义重排。"""
        if not chunks:
            return []

        try:
            embeddings = get_embeddings()
            query_emb = await embeddings.aembed_query(query)
            chunk_texts = [c.content for c in chunks]
            chunk_embs = await embeddings.aembed_documents(chunk_texts)

            scored: list[tuple[float, RetrievedChunk]] = []
            for chunk, emb in zip(chunks, chunk_embs):
                score = self._cosine_similarity(query_emb, emb)
                chunk.score = score
                scored.append((score, chunk))

            scored.sort(key=lambda x: x[0], reverse=True)
            return [chunk for _, chunk in scored[:top_k]]
        except Exception as exc:
            logger.warning("语义过滤失败，返回原始结果: {}", exc)
            return chunks[:top_k]

    def _collect_context(
        self,
        entities: list[HyperEntity],
        edges: list[HyperEdge],
    ) -> list[RetrievedChunk]:
        """将子图中的实体和边信息转化为可读的检索片段。"""
        chunks: list[RetrievedChunk] = []

        for entity in entities:
            props_str = ", ".join(f"{k}: {v}" for k, v in entity.properties.items())
            content = f"[{entity.entity_type.value}] {entity.name}"
            if props_str:
                content += f" — {props_str}"

            chunks.append(RetrievedChunk(
                content=content,
                score=0.0,
                source=f"entity:{entity.entity_id}",
                metadata={
                    "entity_type": entity.entity_type.value,
                    "entity_name": entity.name,
                    "category": entity.category.value,
                },
                retrieval_path=RetrievalPath.STRUCTURED.value,
            ))

        for edge in edges:
            participant_names: list[str] = []
            for pid in edge.participant_ids:
                try:
                    ent = self.graph_store.get_entity(pid)
                    participant_names.append(ent.name)
                except EntityNotFoundError:
                    participant_names.append(pid)

            content = f"[{edge.edge_type.value}] {' — '.join(participant_names)}"
            if edge.properties:
                props = ", ".join(f"{k}: {v}" for k, v in edge.properties.items())
                content += f" ({props})"

            chunks.append(RetrievedChunk(
                content=content,
                score=edge.weight,
                source=f"edge:{edge.edge_id}",
                metadata={
                    "edge_type": edge.edge_type.value,
                    "participants": participant_names,
                },
                retrieval_path=RetrievalPath.STRUCTURED.value,
            ))

        return chunks

    @staticmethod
    def _cosine_similarity(a: list[float], b: list[float]) -> float:
        """计算两个向量的余弦相似度。"""
        dot = sum(x * y for x, y in zip(a, b))
        norm_a = sum(x * x for x in a) ** 0.5
        norm_b = sum(x * x for x in b) ** 0.5
        if norm_a == 0 or norm_b == 0:
            return 0.0
        return dot / (norm_a * norm_b)
