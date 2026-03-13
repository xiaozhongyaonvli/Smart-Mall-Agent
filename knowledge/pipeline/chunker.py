"""文档分块器 — 递归字符切分策略，保留元数据传递。"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any
from uuid import uuid4

from loguru import logger

from config import settings
from core.exceptions import ChunkError
from knowledge.pipeline.document_loader import RawDocument


@dataclass
class DocumentChunk:
    """分块后的文档片段。"""

    chunk_id: str = ""
    content: str = ""
    metadata: dict[str, Any] = field(default_factory=dict)
    source_doc_title: str = ""
    chunk_index: int = 0

    def __post_init__(self):
        if not self.chunk_id:
            self.chunk_id = uuid4().hex


class DocumentChunker:
    """递归分块器 — 按分隔符层级递归切分文本。"""

    def __init__(
        self,
        chunk_size: int | None = None,
        chunk_overlap: int | None = None,
    ):
        self.chunk_size = chunk_size or settings.chunk_size
        self.chunk_overlap = chunk_overlap or settings.chunk_overlap

    def chunk_document(self, doc: RawDocument) -> list[DocumentChunk]:
        """将一个 RawDocument 切分为多个 DocumentChunk。"""
        if not doc.content.strip():
            logger.warning("空文档跳过分块: {}", doc.title)
            return []

        try:
            text_chunks = self.chunk_by_separator(doc.content)
        except Exception as exc:
            raise ChunkError(f"分块失败 (文档={doc.title}): {exc}") from exc

        chunks: list[DocumentChunk] = []
        for idx, text in enumerate(text_chunks):
            chunk = DocumentChunk(
                content=text,
                metadata={
                    **doc.metadata,
                    "category": doc.category.value if hasattr(doc.category, "value") else doc.category,
                    "source_path": doc.source_path,
                },
                source_doc_title=doc.title,
                chunk_index=idx,
            )
            chunks.append(chunk)

        logger.debug("文档 '{}' 切分为 {} 个片段", doc.title, len(chunks))
        return chunks

    def chunk_by_separator(
        self,
        text: str,
        separators: list[str] | None = None,
    ) -> list[str]:
        """按分隔符优先级进行递归切分。"""
        if separators is None:
            separators = ["\n\n", "\n", ". ", " "]

        if not text.strip():
            return []

        # 尝试按当前最优分隔符切分
        for sep in separators:
            if sep in text:
                parts = text.split(sep)
                remaining_seps = [s for s in separators if s != sep]
                merged = self._merge_splits(parts, sep, remaining_seps)
                return merged

        # 没有分隔符可用，强制按字符数切分
        return self._recursive_split(text, self.chunk_size, self.chunk_overlap)

    def _merge_splits(
        self,
        parts: list[str],
        separator: str,
        remaining_seps: list[str],
    ) -> list[str]:
        """将切分后的片段合并为满足 chunk_size 的块，超长片段递归再切。"""
        chunks: list[str] = []
        current = ""

        for part in parts:
            candidate = f"{current}{separator}{part}" if current else part

            if len(candidate) <= self.chunk_size:
                current = candidate
            else:
                # 先把 current 收入结果
                if current:
                    chunks.append(current.strip())
                # 如果 part 本身超长，递归切分
                if len(part) > self.chunk_size and remaining_seps:
                    sub_chunks = self.chunk_by_separator(part, remaining_seps)
                    chunks.extend(sub_chunks)
                    current = ""
                elif len(part) > self.chunk_size:
                    sub_chunks = self._recursive_split(part, self.chunk_size, self.chunk_overlap)
                    chunks.extend(sub_chunks)
                    current = ""
                else:
                    current = part

        if current.strip():
            chunks.append(current.strip())

        # 为相邻块添加 overlap
        if self.chunk_overlap > 0 and len(chunks) > 1:
            chunks = self._add_overlap(chunks)

        return [c for c in chunks if c.strip()]

    def _recursive_split(
        self,
        text: str,
        chunk_size: int,
        overlap: int,
    ) -> list[str]:
        """按固定字符数强制切分（最后兜底）。"""
        chunks: list[str] = []
        start = 0
        text_len = len(text)

        while start < text_len:
            end = min(start + chunk_size, text_len)
            chunk = text[start:end].strip()
            if chunk:
                chunks.append(chunk)
            start = end - overlap if end < text_len else text_len

        return chunks

    def _add_overlap(self, chunks: list[str]) -> list[str]:
        """在块之间添加重叠部分以保持上下文连贯。"""
        result: list[str] = [chunks[0]]
        for i in range(1, len(chunks)):
            prev = chunks[i - 1]
            overlap_text = prev[-self.chunk_overlap :] if len(prev) > self.chunk_overlap else prev
            result.append(overlap_text + " " + chunks[i])
        return result
