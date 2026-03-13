"""配置模块 — 导出全局 settings 单例与日志初始化。"""

from config.settings import Settings, setup_logging

settings = Settings()

__all__ = ["settings", "setup_logging"]
