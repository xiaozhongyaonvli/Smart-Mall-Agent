"""双路径检索融合 — 结构化 + 语义 → 二次 RRF 融合。"""

from __future__ import annotations

import asyncio

from loguru import logger

from config import settings
from core.exceptions import RetrievalError
from knowledge.retrieval.path_semantic import SemanticRetrievalPath
from knowledge.retrieval.path_structured import RetrievedChunk, StructuredRetrievalPath
from models.enums import ProductCategory, RetrievalPath


class RetrievalFusion:
    """双路径融合检索器 — 支持 STRUCTURED / SEMANTIC / HYBRID 三种模式。"""

    def __init__(
        self,
        structured_path: StructuredRetrievalPath | None = None,
        semantic_path: SemanticRetrievalPath | None = None,
    ):
        self.structured_path = structured_path or StructuredRetrievalPath()
        self.semantic_path = semantic_path or SemanticRetrievalPath()

    async def fuse(
        self,
        query: str,
        category: ProductCategory,
        path: RetrievalPath = RetrievalPath.HYBRID,
        top_k: int | None = None,
    ) -> list[RetrievedChunk]:
        """统一检索入口 — 根据 path 选择检索策略。"""
        top_k = top_k or settings.top_k

        try:
            if path == RetrievalPath.STRUCTURED:
                results = await self.structured_path.retrieve(query, category, top_k)
            elif path == RetrievalPath.SEMANTIC:
                results = await self.semantic_path.retrieve(query, category, top_k)
            else:
                # HYBRID: 并行执行两条路径，然后融合
                structured_task = self.structured_path.retrieve(query, category, top_k)
                semantic_task = self.semantic_path.retrieve(query, category, top_k)
                structured_results, semantic_results = await asyncio.gather(
                    structured_task, semantic_task,
                    return_exceptions=True,
                )

                # 处理单路径失败的情况
                if isinstance(structured_results, Exception):
                    logger.warning("结构化检索路径失败: {}", structured_results)
                    structured_results = []
                if isinstance(semantic_results, Exception):
                    logger.warning("语义检索路径失败: {}", semantic_results)
                    semantic_results = []

                results = self._hybrid_fuse(structured_results, semantic_results, top_k)

            # 去重
            results = self._deduplicate(results)

            logger.info(
                "检索融合完成 | 模式={} 结果数={}",
                path.value, len(results),
            )
            return results[:top_k]

        except RetrievalError:
            raise
        except Exception as exc:
            raise RetrievalError(f"检索融合失败: {exc}") from exc

    def _hybrid_fuse(
        self,
        structured_results: list[RetrievedChunk],
        semantic_results: list[RetrievedChunk],
        top_k: int,
    ) -> list[RetrievedChunk]:
        """二次 RRF 融合 — 将两条路径的结果合并排序。"""
        k = settings.rrf_k
        rrf_scores: dict[str, float] = {}
        chunk_map: dict[str, RetrievedChunk] = {}

        # 路径1（结构化）的排名贡献
        for rank, chunk in enumerate(structured_results):
            key = self._chunk_key(chunk)
            rrf_scores[key] = rrf_scores.get(key, 0.0) + 1.0 / (k + rank + 1)
            if key not in chunk_map:
                chunk_map[key] = chunk

        # 路径2（语义）的排名贡献
        for rank, chunk in enumerate(semantic_results):
            key = self._chunk_key(chunk)
            rrf_scores[key] = rrf_scores.get(key, 0.0) + 1.0 / (k + rank + 1)
            if key not in chunk_map:
                chunk_map[key] = chunk

        # 按融合分数降序排列
        sorted_keys = sorted(rrf_scores.keys(), key=lambda x: rrf_scores[x], reverse=True)

        results: list[RetrievedChunk] = []
        for key in sorted_keys[:top_k]:
            chunk = chunk_map[key]
            chunk.score = rrf_scores[key]
            chunk.retrieval_path = RetrievalPath.HYBRID.value
            results.append(chunk)

        return results

    def _deduplicate(self, chunks: list[RetrievedChunk]) -> list[RetrievedChunk]:
        """按内容去重，保留分数最高的版本。"""
        seen: dict[str, RetrievedChunk] = {}
        for chunk in chunks:
            key = self._chunk_key(chunk)
            if key not in seen or chunk.score > seen[key].score:
                seen[key] = chunk
        # 按分数降序
        return sorted(seen.values(), key=lambda c: c.score, reverse=True)

    @staticmethod
    def _chunk_key(chunk: RetrievedChunk) -> str:
        """生成 chunk 的去重键。"""
        return chunk.content[:200].strip().lower()
