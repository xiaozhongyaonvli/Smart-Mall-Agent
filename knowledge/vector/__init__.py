"""vector 包 — 向量存储管理。"""

from knowledge.vector.chroma_client import get_chroma_client
from knowledge.vector.collection_manager import CollectionManager
from knowledge.vector.vector_store import VectorStore

__all__ = ["get_chroma_client", "CollectionManager", "VectorStore"]
