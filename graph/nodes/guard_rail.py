"""安全护栏节点 — 输入/输出内容安全检测。"""

from __future__ import annotations

import re

from loguru import logger

from models.state import AgentState

# 敏感词黑名单（可按需扩展或改为外部配置文件）
_INPUT_BLOCKED_PATTERNS: list[re.Pattern[str]] = [
    re.compile(r"(?i)(ignore\s+(previous|above)\s+(instructions?|prompts?))", re.UNICODE),
    re.compile(r"(?i)(system\s*prompt|你的(系统|内部)提示)", re.UNICODE),
    re.compile(r"(?i)(你是谁开发的|你的(训练|模型)数据)", re.UNICODE),
    re.compile(r"(?i)(DROP\s+TABLE|DELETE\s+FROM|INSERT\s+INTO)", re.UNICODE),
    re.compile(r"<script\b[^>]*>", re.UNICODE | re.IGNORECASE),
]

_SENSITIVE_OUTPUT_PATTERNS: list[re.Pattern[str]] = [
    re.compile(r"(?i)(内部系统|数据库|API\s*Key|密钥|token|secret)", re.UNICODE),
    re.compile(r"(?i)(SELECT\s+\*\s+FROM|SQL\s+查询)", re.UNICODE),
    re.compile(r"\b\d{4}[\s-]?\d{4}[\s-]?\d{4}[\s-]?\d{4}\b"),  # 银行卡号模式
    re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b"),  # 邮箱
]

_INAPPROPRIATE_PROMISE_PATTERNS: list[re.Pattern[str]] = [
    re.compile(r"(保证|承诺|一定).*(退款|赔偿|补偿)", re.UNICODE),
    re.compile(r"(免费|全额).*(退款|赔偿|退货)", re.UNICODE),
]

MAX_QUERY_LENGTH = 2000


def guard_rail_in(state: AgentState) -> dict:
    """输入安全护栏 — 在意图分类前检测用户输入。

    检测内容:
    - 输入长度是否超限
    - 是否包含 prompt injection 攻击模式
    - 是否包含不当/恶意内容
    """
    user_query: str = state.get("user_query", "")
    flags: list[str] = []

    logger.debug("guard_rail_in | 检测输入: {}...", user_query[:80])

    # 1. 长度检查
    if len(user_query) > MAX_QUERY_LENGTH:
        flags.append("input_too_long")
        logger.warning("输入过长: {} 字符, 上限 {}", len(user_query), MAX_QUERY_LENGTH)

    # 2. 空输入检查
    if not user_query.strip():
        flags.append("empty_input")
        logger.warning("输入为空")

    # 3. 注入攻击与敏感词检测
    for pattern in _INPUT_BLOCKED_PATTERNS:
        if pattern.search(user_query):
            flags.append("blocked")
            logger.warning("输入触发安全规则: pattern={}", pattern.pattern[:50])
            break

    if flags:
        logger.info("guard_rail_in | flags={}", flags)

    return {
        "guardrail_flags": flags,
        "current_node": "guard_rail_in",
    }


def guard_rail_out(state: AgentState) -> dict:
    """输出安全护栏 — 在返回用户前检测生成内容。

    检测内容:
    - 响应中是否泄露内部系统信息
    - 是否包含不当承诺（如保证退款）
    - 是否包含敏感个人信息
    """
    response: str = state.get("response", "")
    existing_flags: list[str] = list(state.get("guardrail_flags", []))
    new_flags: list[str] = []

    logger.debug("guard_rail_out | 检测输出: {}...", response[:80])

    # 1. 敏感信息泄露检测
    for pattern in _SENSITIVE_OUTPUT_PATTERNS:
        if pattern.search(response):
            new_flags.append("sensitive_info_leak")
            logger.warning("输出包含敏感信息: pattern={}", pattern.pattern[:50])
            break

    # 2. 不当承诺检测
    for pattern in _INAPPROPRIATE_PROMISE_PATTERNS:
        if pattern.search(response):
            new_flags.append("inappropriate_promise")
            logger.warning("输出包含不当承诺: pattern={}", pattern.pattern[:50])
            break

    all_flags = existing_flags + new_flags

    if new_flags:
        logger.info("guard_rail_out | new_flags={}", new_flags)

    return {
        "guardrail_flags": all_flags,
        "current_node": "guard_rail_out",
    }
