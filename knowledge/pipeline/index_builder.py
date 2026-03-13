"""索引构建器 — 编排完整的知识管道：加载 → 分块 → 抽取 → 消歧 → 入库。"""

from __future__ import annotations

import time
from dataclasses import dataclass
from pathlib import Path

from loguru import logger

from core.exceptions import PipelineError
from knowledge.hypergraph.graph_store import HyperGraphStore
from knowledge.pipeline.chunker import DocumentChunker
from knowledge.pipeline.document_loader import DocumentLoader
from knowledge.pipeline.entity_resolver import EntityResolver
from knowledge.pipeline.relation_extractor import RelationExtractor
from knowledge.vector.vector_store import VectorStore
from models.enums import ContentType, ProductCategory


@dataclass
class IndexBuildResult:
    """单类目索引构建结果。"""

    category: str = ""
    doc_count: int = 0
    chunk_count: int = 0
    entity_count: int = 0
    edge_count: int = 0
    duration_seconds: float = 0.0


class IndexBuilder:
    """全流程索引构建器 — 组合管道各组件完成端到端知识索引。"""

    def __init__(
        self,
        loader: DocumentLoader | None = None,
        chunker: DocumentChunker | None = None,
        extractor: RelationExtractor | None = None,
        resolver: EntityResolver | None = None,
        graph_store: HyperGraphStore | None = None,
        vector_store: VectorStore | None = None,
    ):
        self.loader = loader or DocumentLoader()
        self.chunker = chunker or DocumentChunker()
        self.extractor = extractor or RelationExtractor()
        self.resolver = resolver or EntityResolver()
        self.graph_store = graph_store or HyperGraphStore()
        self.vector_store = vector_store or VectorStore()

    async def build_index(
        self,
        data_dir: str | Path,
        category: ProductCategory,
    ) -> IndexBuildResult:
        """执行完整的索引构建流程。"""
        start = time.perf_counter()
        data_dir = Path(data_dir)

        logger.info("===== 开始构建索引 | 类目={} 数据目录={} =====", category.value, data_dir)

        try:
            return await self._process_category(category, data_dir)
        except Exception as exc:
            raise PipelineError(
                f"索引构建失败 (类目={category.value}): {exc}"
            ) from exc
        finally:
            elapsed = time.perf_counter() - start
            logger.info(
                "===== 索引构建结束 | 类目={} 耗时={:.2f}s =====",
                category.value, elapsed,
            )

    async def build_all(
        self,
        base_data_dir: str | Path = "data/raw",
    ) -> dict[str, IndexBuildResult]:
        """构建所有类目的索引。"""
        base = Path(base_data_dir)
        results: dict[str, IndexBuildResult] = {}

        for category in ProductCategory:
            cat_dir = base / category.value
            if not cat_dir.exists():
                logger.warning("类目目录不存在，跳过: {}", cat_dir)
                continue
            result = await self.build_index(cat_dir, category)
            results[category.value] = result

        total_docs = sum(r.doc_count for r in results.values())
        total_entities = sum(r.entity_count for r in results.values())
        logger.info(
            "全量构建完成 | 类目={} 总文档={} 总实体={}",
            len(results), total_docs, total_entities,
        )
        return results

    async def _process_category(
        self,
        category: ProductCategory,
        data_dir: Path,
    ) -> IndexBuildResult:
        """处理单个类目的完整管道。"""
        start = time.perf_counter()

        # 1. 加载文档
        t0 = time.perf_counter()
        docs = self.loader.load_directory(data_dir, category)
        logger.info("  [1/5] 文档加载 | {} 个文档 | {:.2f}s", len(docs), time.perf_counter() - t0)

        if not docs:
            return IndexBuildResult(category=category.value)

        # 2. 文档分块
        t0 = time.perf_counter()
        all_chunks = []
        for doc in docs:
            chunks = self.chunker.chunk_document(doc)
            all_chunks.extend(chunks)
        logger.info("  [2/5] 文档分块 | {} 个片段 | {:.2f}s", len(all_chunks), time.perf_counter() - t0)

        # 3. 关系抽取
        t0 = time.perf_counter()
        extraction = await self.extractor.extract_from_chunks(all_chunks, category)
        logger.info(
            "  [3/5] 关系抽取 | 实体={} 超边={} | {:.2f}s",
            len(extraction.entities), len(extraction.edges), time.perf_counter() - t0,
        )

        # 4. 实体消歧
        t0 = time.perf_counter()
        resolved_entities = self.resolver.resolve(extraction.entities)
        logger.info(
            "  [4/5] 实体消歧 | {} → {} 个实体 | {:.2f}s",
            len(extraction.entities), len(resolved_entities), time.perf_counter() - t0,
        )

        # 5. 入库
        t0 = time.perf_counter()
        # 5a. 超图存储
        for entity in resolved_entities:
            self.graph_store.add_entity(entity)
        for edge in extraction.edges:
            try:
                self.graph_store.add_edge(edge)
            except Exception as exc:
                logger.warning("超边入库失败: {}", exc)

        # 5b. 向量存储 — 按 content_type 分组写入
        self._store_chunks_to_vector(all_chunks, category)
        logger.info("  [5/5] 数据入库 | {:.2f}s", time.perf_counter() - t0)

        elapsed = time.perf_counter() - start
        return IndexBuildResult(
            category=category.value,
            doc_count=len(docs),
            chunk_count=len(all_chunks),
            entity_count=len(resolved_entities),
            edge_count=len(extraction.edges),
            duration_seconds=round(elapsed, 2),
        )

    async def incremental_update(
        self,
        category: ProductCategory,
        new_documents: list,
    ) -> IndexBuildResult:
        """增量更新：仅处理新增文档，追加到已有索引。"""
        start = time.perf_counter()
        logger.info("增量更新开始 | 类目={} 新文档={}", category.value, len(new_documents))

        all_chunks = []
        for doc in new_documents:
            chunks = self.chunker.chunk_document(doc)
            all_chunks.extend(chunks)

        extraction = await self.extractor.extract_from_chunks(all_chunks, category)
        resolved = self.resolver.resolve(extraction.entities)

        for entity in resolved:
            self.graph_store.add_entity(entity)
        for edge in extraction.edges:
            try:
                self.graph_store.add_edge(edge)
            except Exception:
                pass

        self._store_chunks_to_vector(all_chunks, category)

        elapsed = time.perf_counter() - start
        logger.info("增量更新完成 | 耗时={:.2f}s", elapsed)

        return IndexBuildResult(
            category=category.value,
            doc_count=len(new_documents),
            chunk_count=len(all_chunks),
            entity_count=len(resolved),
            edge_count=len(extraction.edges),
            duration_seconds=round(elapsed, 2),
        )

    def _store_chunks_to_vector(
        self,
        chunks: list,
        category: ProductCategory,
    ) -> None:
        """将分块后的文档写入向量存储，按 content_type 分组。"""
        # 按 content_type 分组
        by_type: dict[ContentType, list] = {}
        for chunk in chunks:
            ct_str = chunk.metadata.get("content_type", ContentType.PRODUCT_INFO.value)
            try:
                ct = ContentType(ct_str)
            except ValueError:
                ct = ContentType.PRODUCT_INFO
            by_type.setdefault(ct, []).append(chunk)

        for content_type, type_chunks in by_type.items():
            texts = [c.content for c in type_chunks]
            metadatas = [c.metadata for c in type_chunks]
            ids = [c.chunk_id for c in type_chunks]
            self.vector_store.add_documents(
                category=category,
                content_type=content_type,
                documents=texts,
                metadatas=metadatas,
                ids=ids,
            )
