"""中间件 — 请求日志 & 简单限流。"""

from __future__ import annotations

import time
from collections import defaultdict

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse, Response
from loguru import logger


class RequestLoggingMiddleware(BaseHTTPMiddleware):
    """记录每个请求的方法、路径、耗时与状态码。"""

    async def dispatch(self, request: Request, call_next) -> Response:
        start = time.perf_counter()
        response = await call_next(request)
        elapsed_ms = (time.perf_counter() - start) * 1000

        logger.info(
            "{method} {path} -> {status} ({elapsed:.1f}ms)",
            method=request.method,
            path=request.url.path,
            status=response.status_code,
            elapsed=elapsed_ms,
        )
        return response


class RateLimitMiddleware(BaseHTTPMiddleware):
    """简单令牌桶限流 — 每 IP 每分钟 max_requests 次。"""

    def __init__(self, app, max_requests: int = 60, window_seconds: int = 60):
        super().__init__(app)
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self._buckets: dict[str, list[float]] = defaultdict(list)

    def _get_client_ip(self, request: Request) -> str:
        forwarded = request.headers.get("x-forwarded-for")
        if forwarded:
            return forwarded.split(",")[0].strip()
        return request.client.host if request.client else "unknown"

    def _cleanup_bucket(self, bucket: list[float], now: float) -> list[float]:
        cutoff = now - self.window_seconds
        return [ts for ts in bucket if ts > cutoff]

    async def dispatch(self, request: Request, call_next) -> Response:
        # 健康检查不限流
        if request.url.path.endswith("/health"):
            return await call_next(request)

        client_ip = self._get_client_ip(request)
        now = time.time()

        bucket = self._cleanup_bucket(self._buckets[client_ip], now)
        self._buckets[client_ip] = bucket

        if len(bucket) >= self.max_requests:
            logger.warning("限流触发: IP={} 请求数={}", client_ip, len(bucket))
            return JSONResponse(
                status_code=429,
                content={"detail": "请求过于频繁，请稍后重试"},
            )

        bucket.append(now)
        return await call_next(request)
