"""路径2: 语义检索 — 多查询改写 → 并行向量检索 → RRF 融合。"""

from __future__ import annotations

import asyncio
import json
from pathlib import Path

from langchain_core.messages import HumanMessage, SystemMessage
from loguru import logger

from config import settings
from core.exceptions import RetrievalError
from core.llm_provider import get_llm
from knowledge.retrieval.path_structured import RetrievedChunk
from knowledge.vector.vector_store import VectorStore
from models.enums import ContentType, ProductCategory, RetrievalPath


_PROMPT_PATH = Path(__file__).resolve().parents[2] / "config" / "prompts" / "query_rewriter.txt"


class SemanticRetrievalPath:
    """路径2: 基于多查询改写与 RRF 融合的语义检索。

    流程: LLM 查询改写(生成3个变体) → 并行向量检索 → RRF 融合排序
    """

    def __init__(self, vector_store: VectorStore | None = None):
        self.vector_store = vector_store or VectorStore()
        self._prompt_template: str | None = None

    @property
    def prompt_template(self) -> str:
        if self._prompt_template is None:
            try:
                self._prompt_template = _PROMPT_PATH.read_text(encoding="utf-8")
            except FileNotFoundError:
                self._prompt_template = (
                    "请将以下查询改写为3个不同角度的检索查询:\n\n{user_query}\n\n"
                    '输出JSON: {{"rewritten_queries": ["查询1", "查询2", "查询3"]}}'
                )
        return self._prompt_template

    async def retrieve(
        self,
        query: str,
        category: ProductCategory,
        top_k: int | None = None,
    ) -> list[RetrievedChunk]:
        """执行语义检索的完整流程。"""
        top_k = top_k or settings.top_k

        try:
            # 1. 查询改写
            queries = await self._rewrite_queries(query)
            queries.insert(0, query)  # 保留原始查询

            # 2. 并行向量检索
            results_dict = await self._parallel_search(queries, category)

            # 3. RRF 融合
            fused = self._rrf_merge(results_dict, k=settings.rrf_k)

            logger.info(
                "语义检索完成 | 改写查询={} 融合结果={}",
                len(queries),
                len(fused),
            )
            return fused[:top_k]

        except RetrievalError:
            raise
        except Exception as exc:
            raise RetrievalError(f"语义检索失败: {exc}") from exc

    async def _rewrite_queries(self, query: str) -> list[str]:
        """通过 LLM 将原始查询改写为多个检索变体。"""
        try:
            llm = get_llm(temperature=0.3)
            prompt = self.prompt_template.format(
                user_query=query,
                intent="",
                conversation_history="",
            )
            messages = [
                SystemMessage(content="你是查询改写专家，帮助提升搜索召回率。"),
                HumanMessage(content=prompt),
            ]
            response = await llm.ainvoke(messages)
            parsed = self._parse_rewrite_output(response.content)
            return parsed
        except Exception as exc:
            logger.warning("查询改写失败，使用原始查询: {}", exc)
            return []

    async def _parallel_search(
        self,
        queries: list[str],
        category: ProductCategory,
    ) -> dict[str, list[dict]]:
        """对多个查询并行执行向量检索。"""
        results: dict[str, list[dict]] = {}

        async def _search_one(q: str) -> tuple[str, list[dict]]:
            # 跨所有内容类型检索
            docs = self.vector_store.query_across_collections(
                query_texts=[q],
                categories=[category],
                content_types=list(ContentType),
                n_results=settings.top_k,
            )
            return q, docs

        tasks = [_search_one(q) for q in queries]
        search_results = await asyncio.gather(*tasks, return_exceptions=True)

        for result in search_results:
            if isinstance(result, Exception):
                logger.warning("并行检索单查询失败: {}", result)
                continue
            q, docs = result
            results[q] = docs

        return results

    def _rrf_merge(
        self,
        results_dict: dict[str, list[dict]],
        k: int = 60,
    ) -> list[RetrievedChunk]:
        """使用 Reciprocal Rank Fusion 融合多路检索结果。

        RRF 公式: score(d) = sum( 1 / (k + rank_i(d)) )
        """
        rrf_scores: dict[str, float] = {}
        content_map: dict[str, dict] = {}

        for _query, docs in results_dict.items():
            for rank, doc in enumerate(docs):
                doc_id = doc.get("id", doc.get("document", "")[:100])
                rrf_scores[doc_id] = rrf_scores.get(doc_id, 0.0) + 1.0 / (k + rank + 1)
                if doc_id not in content_map:
                    content_map[doc_id] = doc

        sorted_ids = sorted(rrf_scores.keys(), key=lambda x: rrf_scores[x], reverse=True)

        chunks: list[RetrievedChunk] = []
        for doc_id in sorted_ids:
            doc = content_map[doc_id]
            chunks.append(RetrievedChunk(
                content=doc.get("document", ""),
                score=rrf_scores[doc_id],
                source=doc.get("collection", doc.get("id", "")),
                metadata=doc.get("metadata", {}),
                retrieval_path=RetrievalPath.SEMANTIC.value,
            ))

        return chunks

    @staticmethod
    def _parse_rewrite_output(output: str) -> list[str]:
        """解析 LLM 查询改写的输出。"""
        text = output.strip()
        # 尝试提取 JSON 代码块
        if "```json" in text:
            start = text.index("```json") + len("```json")
            end_marker = text.find("```", start)
            end = end_marker if end_marker != -1 else len(text)
            text = text[start:end].strip()
        elif "```" in text:
            start = text.index("```") + 3
            end_marker = text.find("```", start)
            end = end_marker if end_marker != -1 else len(text)
            text = text[start:end].strip()

        try:
            data = json.loads(text)
            queries = data.get("rewritten_queries", [])
            return [q for q in queries if isinstance(q, str) and q.strip()]
        except json.JSONDecodeError:
            logger.warning("查询改写输出解析失败: {}", output[:200])
            return []
