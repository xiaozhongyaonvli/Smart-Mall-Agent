"""LLM 关系抽取器 — 调用 LLM 从文本中抽取实体与超图关系。"""

from __future__ import annotations

import asyncio
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from langchain_core.messages import HumanMessage, SystemMessage
from loguru import logger

from config import settings
from core.exceptions import ExtractionError
from core.llm_provider import get_llm
from knowledge.pipeline.chunker import DocumentChunk
from models.entities import HyperEntity
from models.enums import EdgeType, EntityType, ProductCategory
from models.hyperedges import HyperEdge


_PROMPT_PATH = Path(__file__).resolve().parents[2] / "config" / "prompts" / "relation_extractor.txt"

# 并发控制：最多同时调用 LLM 的数量
_MAX_CONCURRENT = 5


@dataclass
class RawRelation:
    """LLM 返回的原始关系三元组。"""

    subject: str = ""
    subject_type: str = ""
    relation: str = ""
    object: str = ""
    object_type: str = ""
    properties: dict[str, Any] = field(default_factory=dict)


@dataclass
class ExtractionResult:
    """一次抽取任务的完整结果。"""

    entities: list[HyperEntity] = field(default_factory=list)
    edges: list[HyperEdge] = field(default_factory=list)
    relations: list[RawRelation] = field(default_factory=list)


class RelationExtractor:
    """基于 LLM 的知识关系抽取器。"""

    def __init__(self):
        self._prompt_template: str | None = None

    @property
    def prompt_template(self) -> str:
        if self._prompt_template is None:
            try:
                self._prompt_template = _PROMPT_PATH.read_text(encoding="utf-8")
            except FileNotFoundError as exc:
                raise ExtractionError(f"未找到关系抽取 prompt 模板: {_PROMPT_PATH}") from exc
        return self._prompt_template

    # ------------------------------------------------------------------
    # 公开 API
    # ------------------------------------------------------------------

    async def extract_from_chunks(
        self,
        chunks: list[DocumentChunk],
        category: ProductCategory,
    ) -> ExtractionResult:
        """批量从多个 chunk 中抽取实体和关系（带并发控制）。"""
        semaphore = asyncio.Semaphore(_MAX_CONCURRENT)
        all_entities: list[HyperEntity] = []
        all_edges: list[HyperEdge] = []
        all_relations: list[RawRelation] = []
        name_to_entity: dict[str, HyperEntity] = {}

        async def _process_one(chunk: DocumentChunk):
            async with semaphore:
                raw_rels = await self.extract_from_text(chunk.content, category)
                return chunk, raw_rels

        tasks = [_process_one(c) for c in chunks]
        results = await asyncio.gather(*tasks, return_exceptions=True)

        for result in results:
            if isinstance(result, Exception):
                logger.warning("关系抽取失败: {}", result)
                continue
            chunk, raw_rels = result
            all_relations.extend(raw_rels)

        # 第二步：将抽取的 prompt JSON 转化为 HyperEntity / HyperEdge
        # 需要合并处理所有 chunk 的 LLM 输出
        combined_text = "\n\n".join(c.content for c in chunks)
        llm_output = await self._call_llm(combined_text, category)
        parsed = self._parse_llm_structured(llm_output)

        if parsed:
            entities_data = parsed.get("entities", [])
            edges_data = parsed.get("edges", [])

            for ent_data in entities_data:
                try:
                    entity_type = EntityType(ent_data.get("entity_type", "product"))
                except ValueError:
                    entity_type = EntityType.PRODUCT
                entity = HyperEntity(
                    entity_type=entity_type,
                    name=ent_data.get("name", ""),
                    category=category,
                    properties=ent_data.get("properties", {}),
                )
                name_to_entity[entity.name] = entity
                all_entities.append(entity)

            for edge_data in edges_data:
                try:
                    edge_type = EdgeType(edge_data.get("edge_type", "has_spec"))
                except ValueError:
                    edge_type = EdgeType.HAS_SPEC
                participants = edge_data.get("participants", [])
                participant_ids = []
                for name in participants:
                    if name in name_to_entity:
                        participant_ids.append(name_to_entity[name].entity_id)
                if len(participant_ids) >= 2:
                    edge = HyperEdge(
                        edge_type=edge_type,
                        participant_ids=participant_ids,
                        weight=edge_data.get("weight", 1.0),
                        properties=edge_data.get("properties", {}),
                    )
                    all_edges.append(edge)

        logger.info(
            "关系抽取完成 | 实体={} 超边={} 原始关系={}",
            len(all_entities), len(all_edges), len(all_relations),
        )
        return ExtractionResult(
            entities=all_entities,
            edges=all_edges,
            relations=all_relations,
        )

    async def extract_from_text(
        self,
        text: str,
        category: ProductCategory,
    ) -> list[RawRelation]:
        """从单段文本中抽取原始关系。"""
        if not text.strip():
            return []

        try:
            output = await self._call_llm(text, category)
            return self._parse_llm_output(output)
        except Exception as exc:
            logger.warning("单段文本关系抽取失败: {}", exc)
            return []

    # ------------------------------------------------------------------
    # 内部方法
    # ------------------------------------------------------------------

    async def _call_llm(self, text: str, category: ProductCategory) -> str:
        """调用 LLM 执行关系抽取。"""
        prompt = self._build_extraction_prompt(text, category)
        llm = get_llm(temperature=0.1)

        try:
            messages = [
                SystemMessage(content="你是知识图谱关系抽取专家，请严格按照指定格式输出。"),
                HumanMessage(content=prompt),
            ]
            response = await llm.ainvoke(messages)
            return response.content
        except Exception as exc:
            raise ExtractionError(f"LLM 关系抽取调用失败: {exc}") from exc

    def _build_extraction_prompt(self, text: str, category: ProductCategory) -> str:
        """构建完整的抽取 prompt。"""
        return self.prompt_template.format(
            category=category.value,
            text=text,
        )

    def _parse_llm_output(self, output: str) -> list[RawRelation]:
        """从 LLM 输出中解析原始关系三元组。"""
        parsed = self._parse_llm_structured(output)
        if not parsed:
            return []

        relations: list[RawRelation] = []
        edges = parsed.get("edges", [])
        entities_map: dict[str, dict] = {}
        for ent in parsed.get("entities", []):
            entities_map[ent.get("name", "")] = ent

        for edge in edges:
            participants = edge.get("participants", [])
            if len(participants) >= 2:
                subject_name = participants[0]
                subject_ent = entities_map.get(subject_name, {})
                for obj_name in participants[1:]:
                    obj_ent = entities_map.get(obj_name, {})
                    relations.append(RawRelation(
                        subject=subject_name,
                        subject_type=subject_ent.get("entity_type", ""),
                        relation=edge.get("edge_type", ""),
                        object=obj_name,
                        object_type=obj_ent.get("entity_type", ""),
                        properties=edge.get("properties", {}),
                    ))
        return relations

    @staticmethod
    def _parse_llm_structured(output: str) -> dict | None:
        """从 LLM 输出中提取 JSON 结构（兼容带 ```json 包裹）。"""
        text = output.strip()
        # 尝试提取 ```json ... ``` 块
        if "```json" in text:
            start = text.index("```json") + len("```json")
            end = text.index("```", start) if "```" in text[start:] else len(text)
            text = text[start:start + (end - start) if end > start else len(text)].strip()
        elif "```" in text:
            start = text.index("```") + 3
            end = text.index("```", start) if "```" in text[start:] else len(text)
            text = text[start:start + (end - start) if end > start else len(text)].strip()

        try:
            return json.loads(text)
        except json.JSONDecodeError:
            logger.warning("LLM 输出 JSON 解析失败，原始输出: {}", output[:200])
            return None
