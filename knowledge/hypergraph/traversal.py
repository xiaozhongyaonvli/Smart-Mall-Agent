"""HyperGraphTraversal — 超图 BFS / DFS 遍历、路径查找与分析。"""

from __future__ import annotations

from collections import deque
from typing import Any, Optional

from loguru import logger

from core.exceptions import TraversalError, EntityNotFoundError
from knowledge.hypergraph.graph_store import HyperGraphStore
from models.entities import HyperEntity
from models.enums import EdgeType, EntityType
from models.hyperedges import HyperEdge


class HyperGraphTraversal:
    """提供基于超图二部结构的遍历与查询能力。"""

    def __init__(self, store: HyperGraphStore) -> None:
        self._store = store

    # ------------------------------------------------------------------ #
    #                        BFS                                           #
    # ------------------------------------------------------------------ #

    def bfs(
        self,
        start_entity_id: str,
        max_depth: int = 2,
        edge_types: Optional[list[EdgeType]] = None,
    ) -> list[tuple[HyperEntity, int]]:
        """从指定实体出发做 BFS 遍历。

        Returns
        -------
        list[tuple[HyperEntity, int]]
            每个元素为 (实体, 深度)，起始实体深度为 0。
        """
        self._ensure_entity_exists(start_entity_id)

        visited: set[str] = {start_entity_id}
        queue: deque[tuple[str, int]] = deque([(start_entity_id, 0)])
        result: list[tuple[HyperEntity, int]] = [
            (self._store.get_entity(start_entity_id), 0)
        ]

        while queue:
            current_id, depth = queue.popleft()
            if depth >= max_depth:
                continue

            try:
                neighbors = self._store.get_neighbors(current_id, edge_types)
            except EntityNotFoundError:
                continue

            for neighbor in neighbors:
                if neighbor.entity_id not in visited:
                    visited.add(neighbor.entity_id)
                    next_depth = depth + 1
                    result.append((neighbor, next_depth))
                    queue.append((neighbor.entity_id, next_depth))

        return result

    # ------------------------------------------------------------------ #
    #                        DFS                                           #
    # ------------------------------------------------------------------ #

    def dfs(
        self,
        start_entity_id: str,
        max_depth: int = 3,
        edge_types: Optional[list[EdgeType]] = None,
    ) -> list[tuple[HyperEntity, int]]:
        """从指定实体出发做 DFS 遍历。

        Returns
        -------
        list[tuple[HyperEntity, int]]
            每个元素为 (实体, 深度)。
        """
        self._ensure_entity_exists(start_entity_id)

        visited: set[str] = set()
        result: list[tuple[HyperEntity, int]] = []

        def _visit(entity_id: str, depth: int) -> None:
            visited.add(entity_id)
            try:
                entity = self._store.get_entity(entity_id)
            except EntityNotFoundError:
                return
            result.append((entity, depth))

            if depth >= max_depth:
                return

            try:
                neighbors = self._store.get_neighbors(entity_id, edge_types)
            except EntityNotFoundError:
                return

            for neighbor in neighbors:
                if neighbor.entity_id not in visited:
                    _visit(neighbor.entity_id, depth + 1)

        _visit(start_entity_id, 0)
        return result

    # ------------------------------------------------------------------ #
    #                        路径查找                                      #
    # ------------------------------------------------------------------ #

    def find_path(
        self,
        source_id: str,
        target_id: str,
        max_depth: int = 4,
    ) -> Optional[list[str]]:
        """BFS 查找两实体间最短路径。

        Returns
        -------
        entity_id 列表（含首尾），无路径返回 None。
        """
        self._ensure_entity_exists(source_id)
        self._ensure_entity_exists(target_id)

        if source_id == target_id:
            return [source_id]

        visited: set[str] = {source_id}
        # (当前实体ID, 路径)
        queue: deque[tuple[str, list[str]]] = deque([(source_id, [source_id])])

        while queue:
            current_id, path = queue.popleft()
            if len(path) - 1 >= max_depth:
                continue

            try:
                neighbors = self._store.get_neighbors(current_id)
            except EntityNotFoundError:
                continue

            for neighbor in neighbors:
                nid = neighbor.entity_id
                new_path = path + [nid]
                if nid == target_id:
                    return new_path
                if nid not in visited:
                    visited.add(nid)
                    queue.append((nid, new_path))

        return None

    # ------------------------------------------------------------------ #
    #                        子图提取                                      #
    # ------------------------------------------------------------------ #

    def extract_subgraph(
        self,
        entity_ids: list[str],
        max_hops: int = 1,
    ) -> dict[str, Any]:
        """以给定实体为中心，向外扩展 max_hops 跳，提取子图。

        Returns
        -------
        dict  {"entities": [entity.to_dict(), ...], "edges": [edge.to_dict(), ...]}
        """
        collected_entity_ids: set[str] = set()
        collected_edge_ids: set[str] = set()

        # 对每个种子实体做 BFS 扩展
        for seed_id in entity_ids:
            try:
                bfs_result = self.bfs(seed_id, max_depth=max_hops)
            except (EntityNotFoundError, TraversalError):
                logger.warning("子图提取跳过不存在的实体: {}", seed_id)
                continue

            for entity, _depth in bfs_result:
                collected_entity_ids.add(entity.entity_id)

        # 收集实体之间的超边 — 只保留所有参与实体都在子图内的超边
        for eid in list(collected_entity_ids):
            try:
                edges = self._store.get_entity_edges(eid)
            except EntityNotFoundError:
                continue
            for edge in edges:
                if set(edge.participant_ids).issubset(collected_entity_ids):
                    collected_edge_ids.add(edge.edge_id)

        entities = []
        for eid in collected_entity_ids:
            try:
                entities.append(self._store.get_entity(eid).to_dict())
            except EntityNotFoundError:
                pass

        edges = []
        for eid in collected_edge_ids:
            try:
                edges.append(self._store.get_edge(eid).to_dict())
            except Exception:
                pass

        return {"entities": entities, "edges": edges}

    # ------------------------------------------------------------------ #
    #                        上下文生成                                    #
    # ------------------------------------------------------------------ #

    def get_entity_context(
        self,
        entity_id: str,
        max_depth: int = 2,
    ) -> str:
        """为实体生成结构化文本上下文描述，供 LLM prompt 使用。"""
        entity = self._store.get_entity(entity_id)
        lines: list[str] = []

        # 实体基本信息
        lines.append(f"[{entity.entity_type.value}] {entity.name}")
        lines.append(f"  类目: {entity.category.value}")
        if entity.properties:
            for key, value in entity.properties.items():
                lines.append(f"  - {key}: {value}")

        # 关联关系
        try:
            edges = self._store.get_entity_edges(entity_id)
        except EntityNotFoundError:
            edges = []

        if edges:
            lines.append("关联关系:")
            for edge in edges:
                other_ids = [pid for pid in edge.participant_ids if pid != entity_id]
                other_names: list[str] = []
                for oid in other_ids:
                    try:
                        other_names.append(self._store.get_entity(oid).name)
                    except EntityNotFoundError:
                        other_names.append(oid)
                names_str = ", ".join(other_names)
                lines.append(f"  - [{edge.edge_type.value}] -> {names_str}")

        # BFS 邻居（depth > 0）
        bfs_result = self.bfs(entity_id, max_depth=max_depth)
        depth_entities: dict[int, list[str]] = {}
        for ent, depth in bfs_result:
            if depth > 0:
                depth_entities.setdefault(depth, []).append(ent.name)

        if depth_entities:
            lines.append("扩展上下文:")
            for depth in sorted(depth_entities.keys()):
                names = ", ".join(depth_entities[depth])
                lines.append(f"  第{depth}跳: {names}")

        return "\n".join(lines)

    # ------------------------------------------------------------------ #
    #                        关联产品查找                                  #
    # ------------------------------------------------------------------ #

    def find_related_products(
        self,
        entity_id: str,
        relation_types: Optional[list[EdgeType]] = None,
        limit: int = 5,
    ) -> list[HyperEntity]:
        """查找与指定实体相关的 product 类型实体。"""
        bfs_result = self.bfs(entity_id, max_depth=2, edge_types=relation_types)
        products: list[HyperEntity] = []

        for entity, depth in bfs_result:
            if entity.entity_type == EntityType.PRODUCT and entity.entity_id != entity_id:
                products.append(entity)
                if len(products) >= limit:
                    break

        return products

    # ------------------------------------------------------------------ #
    #                        重要度计算                                    #
    # ------------------------------------------------------------------ #

    def compute_entity_importance(self, entity_id: str) -> float:
        """基于度中心性计算实体重要度。

        度中心性 = 实体参与的超边数 / 图中总超边数。
        图为空时返回 0.0。
        """
        self._ensure_entity_exists(entity_id)

        stats = self._store.get_stats()
        total_edges = stats["total_edges"]
        if total_edges == 0:
            return 0.0

        try:
            entity_edges = self._store.get_entity_edges(entity_id)
        except EntityNotFoundError:
            return 0.0

        return len(entity_edges) / total_edges

    # ------------------------------------------------------------------ #
    #                        内部工具                                      #
    # ------------------------------------------------------------------ #

    def _ensure_entity_exists(self, entity_id: str) -> None:
        """校验实体存在，不存在则抛出 TraversalError。"""
        try:
            self._store.get_entity(entity_id)
        except EntityNotFoundError as exc:
            raise TraversalError(f"遍历起点实体不存在: {entity_id}") from exc
