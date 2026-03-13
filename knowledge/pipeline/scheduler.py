"""APScheduler 调度器 — 管理知识库的定时全量重建与增量更新。"""

from __future__ import annotations

from typing import Any

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.interval import IntervalTrigger
from loguru import logger

from knowledge.pipeline.index_builder import IndexBuilder
from models.enums import ProductCategory


class KnowledgeScheduler:
    """知识库定时任务调度器。"""

    def __init__(self, index_builder: IndexBuilder | None = None):
        self._scheduler = AsyncIOScheduler()
        self._builder = index_builder or IndexBuilder()

    def start(self) -> None:
        """启动调度器。"""
        if self._scheduler.running:
            logger.warning("调度器已在运行中")
            return
        self._scheduler.start()
        logger.info("知识调度器已启动 | 当前任务数={}", len(self._scheduler.get_jobs()))

    def stop(self) -> None:
        """停止调度器。"""
        if self._scheduler.running:
            self._scheduler.shutdown(wait=False)
            logger.info("知识调度器已停止")

    def add_rebuild_job(
        self,
        category: ProductCategory,
        cron_expr: str = "0 3 * * *",
        data_dir: str = "data/raw",
    ) -> str:
        """添加全量重建定时任务（默认每日凌晨3点）。"""
        parts = cron_expr.split()
        trigger = CronTrigger(
            minute=parts[0] if len(parts) > 0 else "0",
            hour=parts[1] if len(parts) > 1 else "3",
            day=parts[2] if len(parts) > 2 else "*",
            month=parts[3] if len(parts) > 3 else "*",
            day_of_week=parts[4] if len(parts) > 4 else "*",
        )

        job_id = f"rebuild_{category.value}"
        cat_dir = f"{data_dir}/{category.value}"

        self._scheduler.add_job(
            self._run_rebuild,
            trigger=trigger,
            id=job_id,
            replace_existing=True,
            kwargs={"category": category, "data_dir": cat_dir},
        )
        logger.info("已添加全量重建任务 | job_id={} cron={}", job_id, cron_expr)
        return job_id

    def add_incremental_job(
        self,
        category: ProductCategory,
        interval_hours: int = 6,
        data_dir: str = "data/raw",
    ) -> str:
        """添加增量更新定时任务。"""
        trigger = IntervalTrigger(hours=interval_hours)
        job_id = f"incremental_{category.value}"
        cat_dir = f"{data_dir}/{category.value}"

        self._scheduler.add_job(
            self._run_incremental,
            trigger=trigger,
            id=job_id,
            replace_existing=True,
            kwargs={"category": category, "data_dir": cat_dir},
        )
        logger.info("已添加增量更新任务 | job_id={} interval={}h", job_id, interval_hours)
        return job_id

    def list_jobs(self) -> list[dict[str, Any]]:
        """列出所有已注册的调度任务。"""
        jobs = self._scheduler.get_jobs()
        return [
            {
                "job_id": job.id,
                "name": job.name,
                "trigger": str(job.trigger),
                "next_run_time": str(job.next_run_time) if job.next_run_time else None,
            }
            for job in jobs
        ]

    def remove_job(self, job_id: str) -> None:
        """移除指定的调度任务。"""
        self._scheduler.remove_job(job_id)
        logger.info("已移除调度任务: {}", job_id)

    # ------------------------------------------------------------------
    # 内部执行方法
    # ------------------------------------------------------------------

    async def _run_rebuild(self, category: ProductCategory, data_dir: str) -> None:
        """执行全量重建。"""
        logger.info("定时全量重建开始 | 类目={}", category.value)
        try:
            result = await self._builder.build_index(data_dir, category)
            logger.info(
                "定时全量重建完成 | 类目={} 文档={} 实体={} 耗时={:.1f}s",
                result.category, result.doc_count, result.entity_count, result.duration_seconds,
            )
        except Exception as exc:
            logger.error("定时全量重建失败 | 类目={}: {}", category.value, exc)

    async def _run_incremental(self, category: ProductCategory, data_dir: str) -> None:
        """执行增量更新（加载目录中新文件）。"""
        logger.info("定时增量更新开始 | 类目={}", category.value)
        try:
            loader = self._builder.loader
            docs = loader.load_directory(data_dir, category)
            if docs:
                result = await self._builder.incremental_update(category, docs)
                logger.info(
                    "定时增量更新完成 | 类目={} 新文档={} 耗时={:.1f}s",
                    result.category, result.doc_count, result.duration_seconds,
                )
            else:
                logger.info("定时增量更新 | 类目={} 无新文档", category.value)
        except Exception as exc:
            logger.error("定时增量更新失败 | 类目={}: {}", category.value, exc)
