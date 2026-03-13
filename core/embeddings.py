"""Embedding 工厂模块 — 统一创建 Embeddings 实例。

支持的 Provider:
  - openai: OpenAI 官方 Embedding API
  - local: 兼容 OpenAI API 的本地 Embedding 服务
"""

from __future__ import annotations

from typing import Literal

from langchain_core.embeddings import Embeddings
from langchain_openai import OpenAIEmbeddings
from loguru import logger

from config import settings
from core.exceptions import EmbeddingError

ProviderType = Literal["openai", "local"]


def get_embeddings(
    provider: ProviderType | None = None,
    model: str | None = None,
    base_url: str | None = None,
    api_key: str | None = None,
    **kwargs: object,
) -> Embeddings:
    """获取 Embeddings 实例，参数未指定时从全局 settings 读取默认值。

    Parameters
    ----------
    provider:
        ``openai`` / ``local``，默认 ``openai``。
    model:
        Embedding 模型名称。
    base_url:
        API 基础 URL。
    api_key:
        API 密钥。
    **kwargs:
        透传给底层 Embeddings 的额外参数。

    Returns
    -------
    Embeddings
        LangChain Embeddings 实例。

    Raises
    ------
    EmbeddingError
        当 provider 不支持或初始化失败时抛出。
    """
    provider = provider or "openai"
    model = model or settings.embedding_model_name
    base_url = base_url or settings.openai_base_url
    api_key = api_key or settings.openai_api_key

    logger.info("创建 Embeddings | provider={} model={}", provider, model)

    try:
        if provider in ("openai", "local"):
            return OpenAIEmbeddings(
                model=model,
                openai_api_base=base_url,
                openai_api_key=api_key or "not-needed",
                **kwargs,
            )
        raise EmbeddingError(
            f"不支持的 Embedding provider: {provider}",
            detail="支持列表: openai, local",
        )
    except EmbeddingError:
        raise
    except Exception as exc:
        raise EmbeddingError(
            f"创建 Embeddings 失败 (provider={provider})",
            detail=str(exc),
        ) from exc
