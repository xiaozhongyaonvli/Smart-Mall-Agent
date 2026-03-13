"""实体消歧与合并 — 基于名称相似度的实体去重合并。"""

from __future__ import annotations

from difflib import SequenceMatcher

from loguru import logger

from models.entities import HyperEntity


# 名称相似度合并阈值
_SIMILARITY_THRESHOLD = 0.85


class EntityResolver:
    """实体消歧合并器 — 同类型、名称高相似度的实体合并为一个。"""

    def __init__(self, threshold: float = _SIMILARITY_THRESHOLD):
        self.threshold = threshold

    def resolve(self, entities: list[HyperEntity]) -> list[HyperEntity]:
        """去重合并实体列表。

        策略: 遍历实体对，当 entity_type 相同且名称相似度 > threshold 时合并。
        """
        if not entities:
            return []

        # 按类型分组
        by_type: dict[str, list[HyperEntity]] = {}
        for ent in entities:
            key = ent.entity_type.value
            by_type.setdefault(key, []).append(ent)

        resolved: list[HyperEntity] = []
        total_merged = 0

        for etype, group in by_type.items():
            merged_group = self._resolve_group(group)
            total_merged += len(group) - len(merged_group)
            resolved.extend(merged_group)

        if total_merged:
            logger.info("实体消歧完成 | 合并 {} 个重复实体，剩余 {} 个", total_merged, len(resolved))
        return resolved

    def _resolve_group(self, group: list[HyperEntity]) -> list[HyperEntity]:
        """在同类型实体组内进行两两比较与合并。"""
        if len(group) <= 1:
            return list(group)

        # 使用 union-find 风格的合并
        merged_flags = [False] * len(group)
        result: list[HyperEntity] = []

        for i in range(len(group)):
            if merged_flags[i]:
                continue
            primary = group[i]
            for j in range(i + 1, len(group)):
                if merged_flags[j]:
                    continue
                sim = self._compute_similarity(primary, group[j])
                if sim >= self.threshold:
                    primary = self._merge_entities(primary, group[j])
                    merged_flags[j] = True
            result.append(primary)

        return result

    def _compute_similarity(self, e1: HyperEntity, e2: HyperEntity) -> float:
        """计算两个实体的综合相似度（名称权重0.7 + 属性重叠权重0.3）。"""
        name_sim = self._name_similarity(e1.name, e2.name)

        # 属性键交集比例
        keys1 = set(e1.properties.keys())
        keys2 = set(e2.properties.keys())
        if keys1 or keys2:
            prop_sim = len(keys1 & keys2) / max(len(keys1 | keys2), 1)
        else:
            prop_sim = 1.0  # 都没有属性时视为不冲突

        return name_sim * 0.7 + prop_sim * 0.3

    def _merge_entities(self, primary: HyperEntity, duplicate: HyperEntity) -> HyperEntity:
        """将 duplicate 的属性合并到 primary 中。"""
        merged_props = {**duplicate.properties, **primary.properties}
        merged_embedding_ids = list(set(primary.embedding_ids + duplicate.embedding_ids))

        return HyperEntity(
            entity_id=primary.entity_id,
            entity_type=primary.entity_type,
            name=primary.name,
            category=primary.category,
            properties=merged_props,
            embedding_ids=merged_embedding_ids,
        )

    def _normalize_name(self, name: str) -> str:
        """名称标准化 — 去空格、转小写、去除常见后缀。"""
        n = name.strip().lower()
        n = n.replace(" ", "").replace("-", "").replace("_", "")
        # 去除常见的型号后缀变体
        for suffix in ("pro", "max", "plus", "ultra"):
            if n.endswith(suffix):
                break  # 保留有意义的后缀
        return n

    def _name_similarity(self, n1: str, n2: str) -> float:
        """基于标准化名称的字符序列匹配相似度。"""
        norm1 = self._normalize_name(n1)
        norm2 = self._normalize_name(n2)
        if norm1 == norm2:
            return 1.0
        return SequenceMatcher(None, norm1, norm2).ratio()
