"""ChromaDB 客户端初始化 — 全局单例，线程安全。"""

from __future__ import annotations

import threading
from pathlib import Path
from typing import Optional

import chromadb
from chromadb.api import ClientAPI
from loguru import logger

from config import settings
from core.exceptions import VectorStoreError

_client: ClientAPI | None = None
_lock = threading.Lock()


def get_chroma_client(persist_dir: str | Path | None = None) -> ClientAPI:
    """获取 ChromaDB 持久化客户端（线程安全单例）。

    Parameters
    ----------
    persist_dir : 持久化目录，默认取 ``settings.chroma_persist_dir``。
    """
    global _client

    if _client is not None:
        return _client

    with _lock:
        # 双重检查锁定
        if _client is not None:
            return _client

        persist_path = Path(persist_dir or settings.chroma_persist_dir)
        persist_path.mkdir(parents=True, exist_ok=True)

        try:
            _client = chromadb.PersistentClient(path=str(persist_path))
            logger.info("ChromaDB 客户端已初始化 | path={}", persist_path)
            return _client
        except Exception as exc:
            raise VectorStoreError(
                f"初始化 ChromaDB 客户端失败 (path={persist_path}): {exc}"
            ) from exc


def reset_client() -> None:
    """重置客户端单例（仅用于测试）。"""
    global _client
    with _lock:
        _client = None
        logger.debug("ChromaDB 客户端单例已重置")
