"""知识库管理接口 — 上传、重建、统计、删除。"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException
from loguru import logger

from models.schemas import KnowledgeUploadRequest, KnowledgeUploadResponse

router = APIRouter(prefix="/api/v1/knowledge", tags=["knowledge"])


@router.post("/upload", response_model=KnowledgeUploadResponse)
async def upload_knowledge(request: KnowledgeUploadRequest) -> KnowledgeUploadResponse:
    """上传知识文档到指定类目。"""
    try:
        from api.deps import get_index_builder

        builder = get_index_builder()
        result = await builder.build_from_documents(
            category=request.category.value,
            documents=[
                {
                    "title": doc.title,
                    "content": doc.content,
                    "content_type": doc.content_type.value,
                    "metadata": doc.metadata,
                }
                for doc in request.documents
            ],
        )

        return KnowledgeUploadResponse(
            status="success",
            processed_count=result.processed_count,
            entity_count=result.entity_count,
            edge_count=result.edge_count,
        )
    except Exception as exc:
        logger.error("知识上传失败: {}", exc)
        raise HTTPException(status_code=500, detail=f"知识上传失败: {exc}")


@router.post("/rebuild/{category}")
async def rebuild_knowledge(category: str) -> dict:
    """触发指定类目的知识索引重建。"""
    try:
        from api.deps import get_index_builder

        builder = get_index_builder()
        result = await builder.rebuild(category=category)

        return {
            "status": "success",
            "category": category,
            "message": f"类目 {category} 知识索引重建完成",
            "details": {
                "processed_count": result.processed_count,
                "entity_count": result.entity_count,
                "edge_count": result.edge_count,
            },
        }
    except Exception as exc:
        logger.error("知识重建失败 (category={}): {}", category, exc)
        raise HTTPException(status_code=500, detail=f"知识重建失败: {exc}")


@router.get("/stats")
async def knowledge_stats() -> dict:
    """获取知识库整体统计信息。"""
    try:
        from api.deps import get_index_builder

        builder = get_index_builder()
        stats = builder.get_stats()
        return {"status": "success", "data": stats}
    except Exception as exc:
        logger.error("获取知识库统计失败: {}", exc)
        return {
            "status": "degraded",
            "data": {"message": "知识库统计暂不可用", "error": str(exc)},
        }


@router.delete("/{category}/{doc_id}")
async def delete_document(category: str, doc_id: str) -> dict:
    """删除指定类目下的知识文档。"""
    try:
        from api.deps import get_index_builder

        builder = get_index_builder()
        await builder.delete_document(category=category, doc_id=doc_id)

        return {
            "status": "success",
            "message": f"文档 {doc_id} 已从类目 {category} 中删除",
        }
    except Exception as exc:
        logger.error("文档删除失败 (category={}, doc_id={}): {}", category, doc_id, exc)
        raise HTTPException(status_code=500, detail=f"文档删除失败: {exc}")
