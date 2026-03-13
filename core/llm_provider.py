"""LLM 工厂模块 — 统一创建不同 provider 的 ChatModel 实例。

支持的 Provider:
  - openai: OpenAI 官方 API
  - azure: Azure OpenAI Service
  - local: 兼容 OpenAI API 的本地模型 (Ollama / vLLM / etc.)
"""

from __future__ import annotations

from typing import Literal

from langchain_core.language_models import BaseChatModel
from langchain_openai import AzureChatOpenAI, ChatOpenAI
from loguru import logger
from tenacity import (
    retry,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)

from config import settings
from core.exceptions import LLMProviderError

_SUPPORTED_PROVIDERS = ("openai", "azure", "local")

ProviderType = Literal["openai", "azure", "local"]


# ---------------------------------------------------------------------------
# 内部工厂函数
# ---------------------------------------------------------------------------

@retry(
    stop=stop_after_attempt(3),
    wait=wait_exponential(multiplier=1, min=1, max=10),
    retry=retry_if_exception_type((ConnectionError, TimeoutError)),
    reraise=True,
)
def _create_openai_llm(
    model: str,
    temperature: float,
    max_tokens: int,
    base_url: str,
    api_key: str,
    timeout: int,
    **kwargs: object,
) -> ChatOpenAI:
    """创建 OpenAI ChatModel（含重试）。"""
    return ChatOpenAI(
        model=model,
        temperature=temperature,
        max_tokens=max_tokens,
        openai_api_base=base_url,
        openai_api_key=api_key,
        request_timeout=timeout,
        **kwargs,
    )


def _create_azure_llm(
    model: str,
    temperature: float,
    max_tokens: int,
    timeout: int,
    **kwargs: object,
) -> AzureChatOpenAI:
    """创建 Azure OpenAI ChatModel。"""
    return AzureChatOpenAI(
        azure_deployment=model,
        temperature=temperature,
        max_tokens=max_tokens,
        request_timeout=timeout,
        **kwargs,
    )


def _create_local_llm(
    model: str,
    temperature: float,
    max_tokens: int,
    base_url: str,
    api_key: str,
    timeout: int,
    **kwargs: object,
) -> ChatOpenAI:
    """创建兼容 OpenAI API 的本地模型（如 Ollama / vLLM）。"""
    return ChatOpenAI(
        model=model,
        temperature=temperature,
        max_tokens=max_tokens,
        openai_api_base=base_url,
        openai_api_key=api_key or "not-needed",
        request_timeout=timeout,
        **kwargs,
    )


# ---------------------------------------------------------------------------
# 公开 API
# ---------------------------------------------------------------------------

def get_llm(
    provider: ProviderType | None = None,
    model: str | None = None,
    temperature: float | None = None,
    max_tokens: int | None = None,
    base_url: str | None = None,
    api_key: str | None = None,
    timeout: int | None = None,
    **kwargs: object,
) -> BaseChatModel:
    """获取 LLM 实例，参数未指定时从全局 settings 读取默认值。

    Parameters
    ----------
    provider:
        模型供应商，``openai`` / ``azure`` / ``local``，默认 ``openai``。
    model:
        模型名称，默认从 ``settings.openai_model_name`` 读取。
    temperature:
        生成温度。
    max_tokens:
        最大 token 数。
    base_url:
        API 基础 URL（openai / local 时生效）。
    api_key:
        API 密钥。
    timeout:
        请求超时（秒）。
    **kwargs:
        透传给底层 ChatModel 的额外参数。

    Returns
    -------
    BaseChatModel
        LangChain ChatModel 实例。

    Raises
    ------
    LLMProviderError
        当 provider 不支持或初始化失败时抛出。
    """
    provider = provider or "openai"
    model = model or settings.openai_model_name
    temperature = temperature if temperature is not None else settings.temperature
    max_tokens = max_tokens or settings.max_tokens
    base_url = base_url or settings.openai_base_url
    api_key = api_key or settings.openai_api_key
    timeout = timeout or settings.llm_request_timeout

    if provider not in _SUPPORTED_PROVIDERS:
        raise LLMProviderError(
            f"不支持的 LLM provider: {provider}",
            detail=f"支持列表: {_SUPPORTED_PROVIDERS}",
        )

    logger.info(
        "创建 LLM | provider={} model={} temperature={}",
        provider,
        model,
        temperature,
    )

    factory_map = {
        "openai": _create_openai_llm,
        "azure": _create_azure_llm,
        "local": _create_local_llm,
    }

    factory_kwargs: dict[str, object] = {
        "model": model,
        "temperature": temperature,
        "max_tokens": max_tokens,
        "timeout": timeout,
        **kwargs,
    }
    if provider in ("openai", "local"):
        factory_kwargs["base_url"] = base_url
        factory_kwargs["api_key"] = api_key

    try:
        return factory_map[provider](**factory_kwargs)
    except LLMProviderError:
        raise
    except Exception as exc:
        raise LLMProviderError(
            f"创建 LLM 失败 (provider={provider})",
            detail=str(exc),
        ) from exc
