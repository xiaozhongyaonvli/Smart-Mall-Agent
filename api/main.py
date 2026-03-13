"""FastAPI 应用入口 — SmartMall 智能客服 API。"""

from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from loguru import logger

from config import settings
from core.exceptions import SmartMallBaseError, ToolExecutionError
from api.middleware import RequestLoggingMiddleware, RateLimitMiddleware
from api.routes.chat import router as chat_router
from api.routes.knowledge import router as knowledge_router
from api.routes.health import router as health_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    """应用生命周期：启动时初始化资源，关闭时清理。"""
    logger.info("SmartMall 智能客服 API 启动中 (v{})", settings.app_version)

    # 初始化工具注册表
    try:
        import tools  # noqa: F401 — 触发工具自动注册
        from tools import ToolRegistry

        registered = ToolRegistry.list_tools()
        logger.info("已注册 {} 个工具: {}", len(registered), [t["name"] for t in registered])
    except Exception as exc:
        logger.warning("工具注册表初始化异常: {}", exc)

    # 初始化知识调度器
    try:
        from api.deps import get_scheduler

        scheduler = get_scheduler()
        scheduler.start()
        logger.info("知识调度器已启动")
    except Exception as exc:
        logger.warning("知识调度器启动失败(非致命): {}", exc)

    logger.info("SmartMall 智能客服 API 就绪")
    yield

    # 关闭清理
    logger.info("SmartMall 智能客服 API 关闭中")
    try:
        from api.deps import get_scheduler

        scheduler = get_scheduler()
        scheduler.shutdown()
    except Exception:
        pass


app = FastAPI(
    title="SmartMall 智能客服 API",
    description="智慧商城智能客服系统 — 基于 HyperGraphRAG 架构的企业级对话服务",
    version=settings.app_version,
    lifespan=lifespan,
)

# ---- CORS ----
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ---- 自定义中间件 ----
app.add_middleware(RateLimitMiddleware, max_requests=60, window_seconds=60)
app.add_middleware(RequestLoggingMiddleware)

# ---- 路由注册 ----
app.include_router(chat_router)
app.include_router(knowledge_router)
app.include_router(health_router)


# ---- 全局异常处理 ----

@app.exception_handler(ToolExecutionError)
async def tool_execution_error_handler(request: Request, exc: ToolExecutionError):
    logger.error("工具执行错误: {}", exc)
    return JSONResponse(
        status_code=422,
        content=exc.to_dict(),
    )


@app.exception_handler(SmartMallBaseError)
async def smartmall_error_handler(request: Request, exc: SmartMallBaseError):
    logger.error("业务异常 [{}]: {}", exc.error_code, exc)
    return JSONResponse(
        status_code=500,
        content=exc.to_dict(),
    )


@app.exception_handler(Exception)
async def general_error_handler(request: Request, exc: Exception):
    logger.error("未处理异常: {} | {}", type(exc).__name__, exc)
    return JSONResponse(
        status_code=500,
        content={
            "error_code": 0,
            "error_type": "InternalError",
            "message": "服务器内部错误，请稍后重试",
        },
    )
