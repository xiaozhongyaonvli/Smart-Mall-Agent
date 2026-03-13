"""HyperGraphStore — 基于二部图（实体 <-> 超边）的超图存储引擎。

内部使用两个字典分别存储实体和超边，以及正反向邻接索引。
支持持久化到 JSON 文件。线程安全（RLock）。
每个 ProductCategory 对应一个独立的 HyperGraphStore 实例（物理隔离），
由外部调用者管理生命周期。
"""

from __future__ import annotations

import json
import threading
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any, Optional

from loguru import logger

from config import settings
from core.exceptions import (
    EntityNotFoundError,
    EdgeNotFoundError,
    HyperGraphError,
)
from models.entities import HyperEntity
from models.enums import EntityType, EdgeType, ProductCategory
from models.hyperedges import HyperEdge


class HyperGraphStore:
    """超图存储引擎 — 实体与超边的增删查，以及邻接索引维护。

    二部图表示: 实体和超边作为两类节点，通过
    ``_entity_to_edges`` / ``_edge_to_entities`` 双向索引连接。
    """

    def __init__(self, persist_dir: str | Path | None = None) -> None:
        self._persist_dir = Path(persist_dir or settings.hypergraph_persist_dir)
        self._persist_dir.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()

        # 主存储
        self._entities: dict[str, HyperEntity] = {}
        self._edges: dict[str, HyperEdge] = {}

        # 二部图邻接索引: entity_id -> set[edge_id], edge_id -> set[entity_id]
        self._entity_to_edges: dict[str, set[str]] = {}
        self._edge_to_entities: dict[str, set[str]] = {}

        # 按类型索引
        self._type_index: dict[EntityType, set[str]] = {t: set() for t in EntityType}
        self._edge_type_index: dict[EdgeType, set[str]] = {t: set() for t in EdgeType}
        self._category_index: dict[ProductCategory, set[str]] = {
            c: set() for c in ProductCategory
        }

        # 名称 -> 实体 ID 索引（精确匹配用 str，模糊匹配遍历）
        self._name_index: dict[str, str] = {}

        self._load()

    # ------------------------------------------------------------------ #
    #                        实体操作                                      #
    # ------------------------------------------------------------------ #

    def add_entity(self, entity: HyperEntity) -> str:
        """添加实体，自动更新索引。返回 entity_id。"""
        with self._lock:
            eid = entity.entity_id
            if eid in self._entities:
                raise HyperGraphError(f"实体 {eid} 已存在")

            self._entities[eid] = entity
            self._entity_to_edges.setdefault(eid, set())

            # 类型索引
            self._type_index[entity.entity_type].add(eid)
            self._category_index[entity.category].add(eid)
            self._name_index[entity.name.lower().strip()] = eid

            logger.debug(
                "添加实体 | id={} type={} name={}",
                eid,
                entity.entity_type.value,
                entity.name,
            )
            return eid

    def get_entity(self, entity_id: str) -> HyperEntity:
        """根据 ID 获取实体，不存在则抛 EntityNotFoundError。"""
        with self._lock:
            entity = self._entities.get(entity_id)
            if entity is None:
                raise EntityNotFoundError(f"实体不存在: {entity_id}")
            return entity

    def get_entities_by_type(
        self,
        entity_type: EntityType,
        category: Optional[ProductCategory] = None,
    ) -> list[HyperEntity]:
        """按实体类型获取实体列表，可选按类目过滤。"""
        with self._lock:
            ids = self._type_index.get(entity_type, set())
            if category is not None:
                cat_ids = self._category_index.get(category, set())
                ids = ids & cat_ids
            return [self._entities[eid] for eid in ids if eid in self._entities]

    def find_entity_by_name(
        self,
        name: str,
        fuzzy: bool = False,
    ) -> Optional[HyperEntity]:
        """按名称查找实体。fuzzy=True 时使用模糊匹配（阈值 0.6）。"""
        normalized = name.lower().strip()

        with self._lock:
            # 精确匹配
            eid = self._name_index.get(normalized)
            if eid is not None:
                return self._entities.get(eid)

            if not fuzzy:
                return None

            # 模糊匹配：遍历名称索引找最佳候选
            best_score = 0.0
            best_eid: Optional[str] = None
            for stored_name, candidate_eid in self._name_index.items():
                score = SequenceMatcher(None, normalized, stored_name).ratio()
                if score > best_score:
                    best_score = score
                    best_eid = candidate_eid

            if best_score >= 0.6 and best_eid is not None:
                return self._entities.get(best_eid)
            return None

    def remove_entity(self, entity_id: str) -> None:
        """删除实体及其关联的所有超边（级联删除）。"""
        with self._lock:
            entity = self._entities.get(entity_id)
            if entity is None:
                raise EntityNotFoundError(f"实体不存在: {entity_id}")

            # 级联删除关联超边
            related_edge_ids = list(self._entity_to_edges.get(entity_id, set()))
            for eid in related_edge_ids:
                self._remove_edge_internal(eid)

            # 删除索引
            self._type_index[entity.entity_type].discard(entity_id)
            self._category_index[entity.category].discard(entity_id)
            self._name_index.pop(entity.name.lower().strip(), None)
            self._entity_to_edges.pop(entity_id, None)

            del self._entities[entity_id]
            logger.debug("删除实体 | id={} name={}", entity_id, entity.name)

    # ------------------------------------------------------------------ #
    #                        超边操作                                      #
    # ------------------------------------------------------------------ #

    def add_edge(self, edge: HyperEdge) -> str:
        """添加超边，校验参与实体存在性并更新索引。返回 edge_id。"""
        with self._lock:
            eid = edge.edge_id
            if eid in self._edges:
                raise HyperGraphError(f"超边 {eid} 已存在")

            for pid in edge.participant_ids:
                if pid not in self._entities:
                    raise EntityNotFoundError(
                        f"超边引用了不存在的实体: {pid}"
                    )

            self._edges[eid] = edge
            participant_set = set(edge.participant_ids)
            self._edge_to_entities[eid] = participant_set

            for pid in participant_set:
                self._entity_to_edges.setdefault(pid, set()).add(eid)

            self._edge_type_index[edge.edge_type].add(eid)

            logger.debug(
                "添加超边 | id={} type={} participants={}",
                eid,
                edge.edge_type.value,
                edge.participant_ids,
            )
            return eid

    def get_edge(self, edge_id: str) -> HyperEdge:
        """根据 ID 获取超边。"""
        with self._lock:
            edge = self._edges.get(edge_id)
            if edge is None:
                raise EdgeNotFoundError(f"超边不存在: {edge_id}")
            return edge

    def get_edges_by_type(self, edge_type: EdgeType) -> list[HyperEdge]:
        """按超边类型查找。"""
        with self._lock:
            ids = self._edge_type_index.get(edge_type, set())
            return [self._edges[eid] for eid in ids if eid in self._edges]

    def get_entity_edges(
        self,
        entity_id: str,
        edge_types: Optional[list[EdgeType]] = None,
    ) -> list[HyperEdge]:
        """获取实体参与的所有超边，可按类型过滤。"""
        with self._lock:
            if entity_id not in self._entities:
                raise EntityNotFoundError(f"实体不存在: {entity_id}")

            edge_ids = self._entity_to_edges.get(entity_id, set())
            edges = [self._edges[eid] for eid in edge_ids if eid in self._edges]

            if edge_types:
                type_set = set(edge_types)
                edges = [e for e in edges if e.edge_type in type_set]
            return edges

    def get_neighbors(
        self,
        entity_id: str,
        edge_types: Optional[list[EdgeType]] = None,
    ) -> list[HyperEntity]:
        """获取通过超边直接相连的所有邻居实体（不含自身）。"""
        with self._lock:
            if entity_id not in self._entities:
                raise EntityNotFoundError(f"实体不存在: {entity_id}")

            neighbor_ids: set[str] = set()
            edges = self.get_entity_edges(entity_id, edge_types)
            for edge in edges:
                for pid in edge.participant_ids:
                    if pid != entity_id:
                        neighbor_ids.add(pid)

            return [
                self._entities[nid]
                for nid in neighbor_ids
                if nid in self._entities
            ]

    def remove_edge(self, edge_id: str) -> None:
        """删除超边。"""
        with self._lock:
            if edge_id not in self._edges:
                raise EdgeNotFoundError(f"超边不存在: {edge_id}")
            self._remove_edge_internal(edge_id)

    def _remove_edge_internal(self, edge_id: str) -> None:
        """内部方法：删除超边及其索引（调用者须持有锁）。"""
        edge = self._edges.get(edge_id)
        if edge is None:
            return

        for pid in self._edge_to_entities.get(edge_id, set()):
            edges_set = self._entity_to_edges.get(pid)
            if edges_set is not None:
                edges_set.discard(edge_id)

        self._edge_to_entities.pop(edge_id, None)
        self._edge_type_index[edge.edge_type].discard(edge_id)
        del self._edges[edge_id]

        logger.debug("删除超边 | id={} type={}", edge_id, edge.edge_type.value)

    # ------------------------------------------------------------------ #
    #                        统计                                          #
    # ------------------------------------------------------------------ #

    @property
    def entity_count(self) -> int:
        with self._lock:
            return len(self._entities)

    @property
    def edge_count(self) -> int:
        with self._lock:
            return len(self._edges)

    def get_stats(self) -> dict[str, Any]:
        """返回超图统计信息。"""
        with self._lock:
            entity_type_counts = {
                t.value: len(ids) for t, ids in self._type_index.items() if ids
            }
            category_counts = {
                c.value: len(ids) for c, ids in self._category_index.items() if ids
            }
            edge_type_counts = {
                t.value: len(ids) for t, ids in self._edge_type_index.items() if ids
            }
            return {
                "total_entities": len(self._entities),
                "total_edges": len(self._edges),
                "entity_type_counts": entity_type_counts,
                "category_counts": category_counts,
                "edge_type_counts": edge_type_counts,
            }

    # ------------------------------------------------------------------ #
    #                        持久化                                        #
    # ------------------------------------------------------------------ #

    def save(self, path: str | Path | None = None) -> None:
        """将图持久化到 JSON 文件。"""
        with self._lock:
            save_path = Path(path) if path else self._persist_dir / "hypergraph.json"
            save_path.parent.mkdir(parents=True, exist_ok=True)

            data = {
                "entities": {eid: e.to_dict() for eid, e in self._entities.items()},
                "edges": {eid: e.to_dict() for eid, e in self._edges.items()},
            }

        save_path.write_text(
            json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        logger.info(
            "超图已保存 | path={} entities={} edges={}",
            save_path,
            len(data["entities"]),
            len(data["edges"]),
        )

    def load(self, path: str | Path | None = None) -> None:
        """从 JSON 文件加载超图，会清空现有数据。"""
        load_path = Path(path) if path else self._persist_dir / "hypergraph.json"
        if not load_path.exists():
            raise HyperGraphError(f"超图文件不存在: {load_path}")

        try:
            data = json.loads(load_path.read_text(encoding="utf-8"))
        except Exception as exc:
            raise HyperGraphError(f"加载超图失败: {exc}") from exc

        with self._lock:
            self._rebuild_from_data(data)

        logger.info(
            "超图已加载 | path={} entities={} edges={}",
            load_path,
            self.entity_count,
            self.edge_count,
        )

    def _load(self) -> None:
        """初始化时自动从默认持久化路径加载（如果文件存在）。"""
        path = self._persist_dir / "hypergraph.json"
        if not path.exists():
            logger.info("未找到持久化文件，初始化空超图")
            return

        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except Exception as exc:
            raise HyperGraphError(f"加载超图失败: {exc}") from exc

        self._rebuild_from_data(data)
        logger.info(
            "超图已加载 | entities={} edges={}",
            len(self._entities),
            len(self._edges),
        )

    def _rebuild_from_data(self, data: dict) -> None:
        """从序列化数据重建所有内部状态（调用者须持有锁或在初始化期间调用）。"""
        # 清空
        self._entities.clear()
        self._edges.clear()
        self._entity_to_edges.clear()
        self._edge_to_entities.clear()
        self._type_index = {t: set() for t in EntityType}
        self._edge_type_index = {t: set() for t in EdgeType}
        self._category_index = {c: set() for c in ProductCategory}
        self._name_index.clear()

        # 先加载实体
        for eid, edata in data.get("entities", {}).items():
            entity = HyperEntity.from_dict(edata)
            self._entities[entity.entity_id] = entity
            self._entity_to_edges.setdefault(entity.entity_id, set())
            self._type_index[entity.entity_type].add(entity.entity_id)
            self._category_index[entity.category].add(entity.entity_id)
            self._name_index[entity.name.lower().strip()] = entity.entity_id

        # 再加载超边
        for eid, edata in data.get("edges", {}).items():
            edge = HyperEdge.from_dict(edata)
            self._edges[edge.edge_id] = edge
            participant_set = set(edge.participant_ids)
            self._edge_to_entities[edge.edge_id] = participant_set
            for pid in participant_set:
                self._entity_to_edges.setdefault(pid, set()).add(edge.edge_id)
            self._edge_type_index[edge.edge_type].add(edge.edge_id)
