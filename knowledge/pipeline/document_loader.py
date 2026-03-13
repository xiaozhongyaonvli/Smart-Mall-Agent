"""文档加载器 — 从磁盘读取 .md / .txt / .json 文件并封装为 RawDocument。"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from loguru import logger

from core.exceptions import DocumentLoadError
from models.enums import ContentType, ProductCategory


_EXTENSION_LOADERS: dict[str, str] = {
    ".md": "load_markdown",
    ".txt": "load_text",
    ".json": "load_json",
}

_CONTENT_TYPE_KEYWORDS: dict[str, ContentType] = {
    "faq": ContentType.FAQ,
    "review": ContentType.USER_REVIEW,
    "评价": ContentType.USER_REVIEW,
    "评测": ContentType.USER_REVIEW,
    "常见问题": ContentType.FAQ,
}


@dataclass
class RawDocument:
    """从磁盘加载后的原始文档。"""

    title: str
    content: str
    metadata: dict[str, Any] = field(default_factory=dict)
    category: ProductCategory = ProductCategory.PHONES
    source_path: str = ""


class DocumentLoader:
    """统一文档加载器 — 支持 markdown / 纯文本 / JSON 格式。"""

    def load_directory(
        self,
        dir_path: str | Path,
        category: ProductCategory,
    ) -> list[RawDocument]:
        """递归加载目录下所有支持格式的文件。"""
        dir_path = Path(dir_path)
        if not dir_path.exists():
            raise DocumentLoadError(f"目录不存在: {dir_path}")
        if not dir_path.is_dir():
            raise DocumentLoadError(f"路径不是目录: {dir_path}")

        docs: list[RawDocument] = []
        for ext in _EXTENSION_LOADERS:
            for file_path in sorted(dir_path.rglob(f"*{ext}")):
                try:
                    doc = self.load_file(file_path, category)
                    docs.append(doc)
                except DocumentLoadError:
                    logger.warning("跳过加载失败的文件: {}", file_path)
        logger.info("目录 {} 共加载 {} 个文档 (类目={})", dir_path, len(docs), category.value)
        return docs

    def load_file(
        self,
        file_path: str | Path,
        category: ProductCategory,
    ) -> RawDocument:
        """根据文件后缀选择合适的加载器。"""
        file_path = Path(file_path)
        if not file_path.exists():
            raise DocumentLoadError(f"文件不存在: {file_path}")

        ext = file_path.suffix.lower()
        loader_name = _EXTENSION_LOADERS.get(ext)
        if loader_name is None:
            raise DocumentLoadError(f"不支持的文件格式 '{ext}': {file_path}")

        loader = getattr(self, loader_name)
        doc: RawDocument = loader(file_path)
        doc.category = category
        doc.source_path = str(file_path)

        # 自动推断 content_type
        if "content_type" not in doc.metadata:
            doc.metadata["content_type"] = self._infer_content_type(file_path, doc.content)

        return doc

    def load_markdown(self, path: str | Path) -> RawDocument:
        """加载 Markdown 文件。"""
        path = Path(path)
        try:
            text = path.read_text(encoding="utf-8")
        except Exception as exc:
            raise DocumentLoadError(f"读取 Markdown 文件失败: {path} — {exc}") from exc

        title = self._extract_md_title(text, path)
        return RawDocument(
            title=title,
            content=text,
            metadata={"format": "markdown"},
        )

    def load_text(self, path: str | Path) -> RawDocument:
        """加载纯文本文件。"""
        path = Path(path)
        try:
            text = path.read_text(encoding="utf-8")
        except Exception as exc:
            raise DocumentLoadError(f"读取文本文件失败: {path} — {exc}") from exc

        title = path.stem.replace("_", " ").title()
        return RawDocument(
            title=title,
            content=text,
            metadata={"format": "text"},
        )

    def load_json(self, path: str | Path) -> RawDocument:
        """加载 JSON 文件（需包含 title / content 字段或为产品数据结构）。"""
        path = Path(path)
        try:
            raw = path.read_text(encoding="utf-8")
            data = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise DocumentLoadError(f"JSON 解析失败: {path} — {exc}") from exc
        except Exception as exc:
            raise DocumentLoadError(f"读取 JSON 文件失败: {path} — {exc}") from exc

        if isinstance(data, dict):
            title = data.get("title", data.get("name", path.stem))
            content = data.get("content", data.get("description", json.dumps(data, ensure_ascii=False)))
            metadata = {k: v for k, v in data.items() if k not in ("title", "content", "name", "description")}
            metadata["format"] = "json"
        else:
            title = path.stem
            content = json.dumps(data, ensure_ascii=False)
            metadata = {"format": "json"}

        return RawDocument(title=str(title), content=content, metadata=metadata)

    # ------------------------------------------------------------------
    # 内部工具
    # ------------------------------------------------------------------

    @staticmethod
    def _extract_md_title(text: str, path: Path) -> str:
        """从 Markdown 文本中提取第一个 # 标题，回退到文件名。"""
        for line in text.splitlines():
            stripped = line.strip()
            if stripped.startswith("# ") and not stripped.startswith("## "):
                return stripped[2:].strip()
        return path.stem.replace("_", " ").title()

    @staticmethod
    def _infer_content_type(path: Path, content: str) -> str:
        """根据文件名和内容关键词推断内容类型。"""
        name_lower = path.stem.lower()
        content_lower = content[:500].lower()

        for keyword, ctype in _CONTENT_TYPE_KEYWORDS.items():
            if keyword in name_lower or keyword in content_lower:
                return ctype.value

        return ContentType.PRODUCT_INFO.value
