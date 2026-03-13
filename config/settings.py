"""全局配置 — 通过 pydantic-settings 从环境变量 / .env 文件加载。

支持多环境分层配置 (development / staging / production)。
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Literal

from loguru import logger
from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """SmartMall 智能客服 Agent 全局配置。

    配置优先级: 环境变量 > .env 文件 > 默认值
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # ---- 运行环境 ----
    environment: Literal["development", "staging", "production"] = "development"
    debug: bool = False

    # ---- LLM ----
    openai_api_key: str = ""
    openai_base_url: str = "https://api.openai.com/v1"
    openai_model_name: str = "gpt-4o"
    embedding_model_name: str = "text-embedding-3-small"
    llm_request_timeout: int = 30

    # ---- 存储 ----
    chroma_persist_dir: str = "./data/chroma"
    hypergraph_persist_dir: str = "./data/hypergraph"

    # ---- 日志 ----
    log_level: str = "INFO"
    log_dir: str = "./logs"
    log_rotation: str = "50 MB"
    log_retention: str = "30 days"

    # ---- API 服务 ----
    api_host: str = "0.0.0.0"
    api_port: int = 8000
    api_workers: int = 1
    cors_origins: list[str] = ["http://localhost:8501"]

    # ---- 文本切分 ----
    chunk_size: int = 512
    chunk_overlap: int = 64

    # ---- 检索 ----
    top_k: int = 10
    rrf_k: int = 60

    # ---- 生成 ----
    temperature: float = 0.3
    max_tokens: int = 2048

    # ---- 会话 ----
    max_conversation_turns: int = 20
    session_ttl_seconds: int = 1800

    # ---- 限流 ----
    rate_limit_per_minute: int = 60

    # ---- 安全 ----
    guardrail_max_input_length: int = 2000

    # ---- 版本 ----
    app_version: str = "1.0.0"

    # -- 派生属性 --

    @property
    def chroma_persist_path(self) -> Path:
        return Path(self.chroma_persist_dir)

    @property
    def hypergraph_persist_path(self) -> Path:
        return Path(self.hypergraph_persist_dir)

    @property
    def log_path(self) -> Path:
        return Path(self.log_dir)

    @property
    def is_production(self) -> bool:
        return self.environment == "production"

    # -- 校验 --

    @field_validator("log_level")
    @classmethod
    def _validate_log_level(cls, v: str) -> str:
        allowed = {"TRACE", "DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}
        v_upper = v.upper()
        if v_upper not in allowed:
            raise ValueError(f"log_level 必须为 {allowed} 之一，当前: {v}")
        return v_upper


def setup_logging(cfg: Settings) -> None:
    """根据 Settings 配置 loguru 日志。"""
    logger.remove()

    # 控制台输出
    log_format = (
        "<green>{time:YYYY-MM-DD HH:mm:ss.SSS}</green> | "
        "<level>{level: <8}</level> | "
        "<cyan>{name}</cyan>:<cyan>{function}</cyan>:<cyan>{line}</cyan> - "
        "<level>{message}</level>"
    )
    logger.add(sys.stderr, level=cfg.log_level, format=log_format, colorize=True)

    # 文件输出
    cfg.log_path.mkdir(parents=True, exist_ok=True)
    logger.add(
        str(cfg.log_path / "smartmall_{time:YYYY-MM-DD}.log"),
        level=cfg.log_level,
        format=log_format,
        rotation=cfg.log_rotation,
        retention=cfg.log_retention,
        encoding="utf-8",
        enqueue=True,  # 线程安全
    )

    # 错误日志单独文件
    logger.add(
        str(cfg.log_path / "error_{time:YYYY-MM-DD}.log"),
        level="ERROR",
        format=log_format,
        rotation=cfg.log_rotation,
        retention=cfg.log_retention,
        encoding="utf-8",
        enqueue=True,
    )
