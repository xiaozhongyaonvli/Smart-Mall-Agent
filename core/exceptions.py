"""自定义异常体系 — SmartMall 智能客服 Agent 统一异常层次。

每个异常携带 error_code，便于前端/监控系统统一识别与处理。
错误码约定:
  - 1xxx: LLM / Embedding 相关
  - 2xxx: 超图相关
  - 3xxx: 向量存储相关
  - 4xxx: 检索相关
  - 5xxx: 知识管道相关
  - 6xxx: 工具调用相关
  - 7xxx: 安全护栏相关
"""

from __future__ import annotations


class SmartMallBaseError(Exception):
    """所有 SmartMall 异常的基类。

    Attributes:
        error_code: 业务错误码
        message: 人类可读的错误信息
        detail: 可选的附加细节（用于日志，不暴露给终端用户）
    """

    error_code: int = 0
    default_message: str = "系统内部错误，请稍后重试"

    def __init__(
        self,
        message: str | None = None,
        *,
        detail: str | None = None,
    ) -> None:
        self.message = message or self.default_message
        self.detail = detail
        super().__init__(self.message)

    def to_dict(self) -> dict[str, object]:
        """序列化为 API 友好的字典。"""
        return {
            "error_code": self.error_code,
            "error_type": type(self).__name__,
            "message": self.message,
        }


# ---- LLM / Embedding (1xxx) ----

class LLMProviderError(SmartMallBaseError):
    """LLM 调用或初始化失败。"""
    error_code = 1001
    default_message = "AI 模型服务暂时不可用"


class EmbeddingError(SmartMallBaseError):
    """Embedding 调用或初始化失败。"""
    error_code = 1002
    default_message = "向量化服务暂时不可用"


# ---- HyperGraph (2xxx) ----

class HyperGraphError(SmartMallBaseError):
    """超图操作失败的基类。"""
    error_code = 2000
    default_message = "知识图谱操作失败"


class EntityNotFoundError(HyperGraphError):
    """实体未找到。"""
    error_code = 2001
    default_message = "指定的知识实体不存在"


class EdgeNotFoundError(HyperGraphError):
    """超边未找到。"""
    error_code = 2002
    default_message = "指定的知识关系不存在"


class TraversalError(HyperGraphError):
    """图遍历失败。"""
    error_code = 2003
    default_message = "知识图谱遍历失败"


# ---- VectorStore (3xxx) ----

class VectorStoreError(SmartMallBaseError):
    """向量存储操作失败。"""
    error_code = 3001
    default_message = "向量存储服务异常"


# ---- Retrieval (4xxx) ----

class RetrievalError(SmartMallBaseError):
    """检索流程失败。"""
    error_code = 4001
    default_message = "知识检索失败"


# ---- Pipeline (5xxx) ----

class PipelineError(SmartMallBaseError):
    """知识处理流水线失败的基类。"""
    error_code = 5000
    default_message = "知识处理流水线异常"


class DocumentLoadError(PipelineError):
    """文档加载失败。"""
    error_code = 5001
    default_message = "文档加载失败"


class ChunkError(PipelineError):
    """文本切分失败。"""
    error_code = 5002
    default_message = "文本切分失败"


class ExtractionError(PipelineError):
    """实体/关系抽取失败。"""
    error_code = 5003
    default_message = "知识抽取失败"


# ---- Tool (6xxx) ----

class ToolExecutionError(SmartMallBaseError):
    """工具调用执行失败。"""
    error_code = 6001
    default_message = "业务工具调用失败"


# ---- GuardRail (7xxx) ----

class GuardRailError(SmartMallBaseError):
    """安全护栏拦截。"""
    error_code = 7001
    default_message = "您的请求因安全策略被拦截"
