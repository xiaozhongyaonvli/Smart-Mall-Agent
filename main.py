"""SmartMall 智能客服 — 项目主入口。

用法:
    python main.py --mode api       # 启动 FastAPI 服务
    python main.py --mode ui        # 启动 Streamlit 前端
    python main.py --mode build-index  # 运行知识索引构建
    python main.py --mode all       # 同时启动 API + UI
"""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

from loguru import logger

from config import settings

# ---------------------------------------------------------------------------
# 日志配置
# ---------------------------------------------------------------------------

logger.remove()
logger.add(
    sys.stderr,
    level=settings.log_level,
    format="<green>{time:YYYY-MM-DD HH:mm:ss}</green> | <level>{level:<8}</level> | <cyan>{name}</cyan>:<cyan>{line}</cyan> - <level>{message}</level>",
    colorize=True,
)
logger.add(
    "logs/smartmall_{time:YYYY-MM-DD}.log",
    level="DEBUG",
    rotation="00:00",
    retention="7 days",
    encoding="utf-8",
)


# ---------------------------------------------------------------------------
# 启动函数
# ---------------------------------------------------------------------------

def start_api():
    """启动 FastAPI 服务。"""
    import uvicorn

    logger.info(
        "启动 API 服务 | host={} port={}",
        settings.api_host,
        settings.api_port,
    )
    uvicorn.run(
        "api.main:app",
        host=settings.api_host,
        port=settings.api_port,
        reload=False,
        log_level=settings.log_level.lower(),
    )


def start_ui():
    """启动 Streamlit 前端。"""
    ui_path = Path(__file__).parent / "ui" / "streamlit_app.py"
    logger.info("启动 Streamlit UI | {}", ui_path)
    subprocess.run(
        [sys.executable, "-m", "streamlit", "run", str(ui_path), "--server.port=8501"],
        check=True,
    )


def build_index():
    """运行知识索引构建。"""
    import asyncio

    from knowledge.pipeline.index_builder import IndexBuilder

    logger.info("开始知识索引构建")

    async def _build():
        builder = IndexBuilder()
        results = await builder.build_all()
        for cat, result in results.items():
            logger.info(
                "  类目={} | 文档={} 片段={} 实体={} 超边={} 耗时={:.1f}s",
                cat,
                result.doc_count,
                result.chunk_count,
                result.entity_count,
                result.edge_count,
                result.duration_seconds,
            )

    asyncio.run(_build())
    logger.info("知识索引构建结束")


def start_all():
    """同时启动 API 与 UI（API 在当前进程，UI 在子进程）。"""
    ui_path = Path(__file__).parent / "ui" / "streamlit_app.py"
    logger.info("启动 All-in-One 模式: API + UI")

    # 子进程启动 Streamlit
    ui_proc = subprocess.Popen(
        [sys.executable, "-m", "streamlit", "run", str(ui_path), "--server.port=8501"],
    )

    try:
        start_api()
    finally:
        ui_proc.terminate()
        ui_proc.wait(timeout=5)


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(
        description="SmartMall 智能客服 — 项目主入口",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    parser.add_argument(
        "--mode",
        choices=["api", "ui", "build-index", "all"],
        default="api",
        help="运行模式 (默认: api)",
    )
    args = parser.parse_args()

    logger.info("SmartMall 智能客服 v{} | mode={}", settings.app_version, args.mode)

    dispatch = {
        "api": start_api,
        "ui": start_ui,
        "build-index": build_index,
        "all": start_all,
    }
    dispatch[args.mode]()


if __name__ == "__main__":
    main()
