"""意图分类节点 — 基于 LLM 判断用户意图。"""

from __future__ import annotations

import json
from pathlib import Path

from langchain_core.messages import HumanMessage
from loguru import logger

from config import settings
from core.llm_provider import get_llm
from core.exceptions import LLMProviderError
from models.enums import IntentType
from models.state import AgentState

_PROMPT_PATH = Path(__file__).resolve().parents[2] / "config" / "prompts" / "intent_classifier.txt"


def _load_prompt() -> str:
    """加载意图分类 prompt 模板。"""
    return _PROMPT_PATH.read_text(encoding="utf-8")


def _format_history(history: list[dict]) -> str:
    """格式化对话历史供 prompt 使用。"""
    if not history:
        return "(无)"
    lines = []
    for turn in history[-6:]:  # 最近 6 轮
        role = turn.get("role", "unknown")
        content = turn.get("content", "")
        lines.append(f"{role}: {content}")
    return "\n".join(lines)


def _parse_intent_response(raw: str) -> tuple[IntentType, float, str]:
    """解析 LLM 输出的 JSON，提取 intent / confidence / reasoning。"""
    # 尝试从 markdown 代码块中提取 JSON
    text = raw.strip()
    if "```json" in text:
        text = text.split("```json", 1)[1]
        text = text.split("```", 1)[0]
    elif "```" in text:
        text = text.split("```", 1)[1]
        text = text.split("```", 1)[0]

    data = json.loads(text.strip())

    intent_str = data.get("intent", "other")
    confidence = float(data.get("confidence", 0.5))
    reasoning = data.get("reasoning", "")

    # 将字符串映射到枚举
    try:
        intent = IntentType(intent_str)
    except ValueError:
        logger.warning("未知意图值: {}, 降级为 OTHER", intent_str)
        intent = IntentType.OTHER
        confidence = min(confidence, 0.5)

    return intent, confidence, reasoning


def classify_intent(state: AgentState) -> dict:
    """意图分类节点 — 调用 LLM 判断用户消息的意图类型与置信度。

    Returns
    -------
    dict
        包含 intent, intent_confidence, current_node
    """
    user_query: str = state.get("user_query", "")
    history: list[dict] = state.get("conversation_history", [])

    logger.info("classify_intent | query={}...", user_query[:60])

    try:
        prompt_template = _load_prompt()
        prompt_text = prompt_template.format(
            user_message=user_query,
            conversation_history=_format_history(history),
        )

        llm = get_llm(temperature=0.1, max_tokens=256)
        response = llm.invoke([HumanMessage(content=prompt_text)])
        raw_output = response.content

        intent, confidence, reasoning = _parse_intent_response(raw_output)

        logger.info(
            "classify_intent | intent={} confidence={:.2f} reasoning={}",
            intent.value, confidence, reasoning,
        )

        return {
            "intent": intent,
            "intent_confidence": confidence,
            "current_node": "intent_classifier",
        }

    except (json.JSONDecodeError, KeyError) as exc:
        logger.error("意图分类输出解析失败: {}", exc)
        return {
            "intent": IntentType.OTHER,
            "intent_confidence": 0.3,
            "current_node": "intent_classifier",
            "error": f"意图分类解析失败: {exc}",
        }
    except LLMProviderError as exc:
        logger.error("意图分类 LLM 调用失败: {}", exc)
        return {
            "intent": IntentType.OTHER,
            "intent_confidence": 0.0,
            "current_node": "intent_classifier",
            "error": f"LLM 调用失败: {exc}",
        }
    except Exception as exc:
        logger.error("意图分类未知异常: {}", exc)
        return {
            "intent": IntentType.OTHER,
            "intent_confidence": 0.0,
            "current_node": "intent_classifier",
            "error": str(exc),
        }
