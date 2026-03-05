"""
LiteGraph - 轻量级知识图谱

基于 SQLite 实现, 无需 Neo4j/FalkorDB 等外部图数据库
支持:
- 实体-关系-实体 三元组
- 时间感知 (valid_from / valid_until)
- 1-N 跳邻居查询
- 路径发现
"""

import json
import hashlib
from datetime import datetime, timezone
from typing import List, Optional, Dict, Any, Tuple, Set
from dataclasses import dataclass


@dataclass
class Edge:
    """图谱中的一条边"""
    id: str
    source_entity: str
    target_entity: str
    relation_type: str
    weight: float = 1.0
    valid_from: Optional[str] = None
    valid_until: Optional[str] = None
    source_fact_id: Optional[str] = None
    created_at: str = ""
    metadata: Optional[Dict] = None


@dataclass
class GraphNode:
    """图谱中的一个节点 (带邻居信息)"""
    entity: str
    entity_type: Optional[str] = None
    edges: Optional[List[Edge]] = None
    attributes: Optional[Dict] = None


class LiteGraph:
    """轻量级知识图谱, 基于 SQLite"""

    def __init__(self, db_connection_factory):
        """
        Args:
            db_connection_factory: 返回 SQLite connection 的可调用对象
        """
        self._db_factory = db_connection_factory
        self._init_tables()

    def _init_tables(self):
        """初始化图谱表"""
        conn = self._db_factory()
        cursor = conn.cursor()

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS edges (
                id TEXT PRIMARY KEY,
                source_entity TEXT NOT NULL,
                target_entity TEXT NOT NULL,
                relation_type TEXT NOT NULL,
                weight REAL DEFAULT 1.0,
                valid_from TEXT,
                valid_until TEXT,
                source_fact_id TEXT,
                created_at TEXT NOT NULL,
                metadata TEXT
            )
        """)

        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_edges_source
            ON edges(source_entity)
        """)
        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_edges_target
            ON edges(target_entity)
        """)
        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_edges_relation
            ON edges(relation_type)
        """)

        conn.commit()
        conn.close()

    def _generate_id(self, *parts) -> str:
        """生成边的唯一ID"""
        content = "|".join(str(p) for p in parts)
        timestamp = datetime.now(timezone.utc).isoformat()
        return hashlib.sha256(f"{content}{timestamp}".encode()).hexdigest()[:12]

    def add_edge(self, source: str, target: str, relation_type: str,
                 weight: float = 1.0, valid_from: str = None,
                 source_fact_id: str = None, metadata: Dict = None) -> str:
        """
        添加一条边

        Args:
            source: 源实体名
            target: 目标实体名
            relation_type: 关系类型
            weight: 关系权重
            valid_from: 有效起始时间
            source_fact_id: 关联的事实ID
            metadata: 额外元数据

        Returns:
            边ID
        """
        edge_id = self._generate_id(source, target, relation_type)
        now = datetime.now(timezone.utc).isoformat()

        conn = self._db_factory()
        cursor = conn.cursor()

        # 检查是否已存在相同的边
        cursor.execute("""
            SELECT id FROM edges
            WHERE source_entity = ? AND target_entity = ? AND relation_type = ?
            AND valid_until IS NULL
        """, (source, target, relation_type))
        existing = cursor.fetchone()

        if existing:
            # 更新权重
            cursor.execute("""
                UPDATE edges SET weight = weight + ?, metadata = ?
                WHERE id = ?
            """, (0.1, json.dumps(metadata) if metadata else None, existing[0]))
            edge_id = existing[0]
        else:
            cursor.execute("""
                INSERT INTO edges (id, source_entity, target_entity, relation_type,
                                   weight, valid_from, source_fact_id, created_at, metadata)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (edge_id, source, target, relation_type, weight,
                  valid_from or now, source_fact_id, now,
                  json.dumps(metadata) if metadata else None))

        conn.commit()
        conn.close()
        return edge_id

    def invalidate_edge(self, edge_id: str, invalid_at: str = None):
        """标记边失效 (时间感知)"""
        invalid_at = invalid_at or datetime.now(timezone.utc).isoformat()
        conn = self._db_factory()
        cursor = conn.cursor()
        cursor.execute(
            "UPDATE edges SET valid_until = ? WHERE id = ?",
            (invalid_at, edge_id)
        )
        conn.commit()
        conn.close()

    def get_neighbors(self, entity: str, depth: int = 1,
                      relation_type: str = None,
                      include_invalid: bool = False) -> List[GraphNode]:
        """
        获取实体的邻居节点

        Args:
            entity: 实体名
            depth: 查询深度 (1=直接邻居, 2=二跳)
            relation_type: 可选的关系类型过滤
            include_invalid: 是否包含已失效的边

        Returns:
            邻居节点列表
        """
        visited: Set[str] = {entity}
        current_level = [entity]
        all_nodes: List[GraphNode] = []

        conn = self._db_factory()
        cursor = conn.cursor()

        for d in range(depth):
            next_level = []
            for ent in current_level:
                # 查找出边
                query = """
                    SELECT * FROM edges
                    WHERE source_entity = ?
                """
                params = [ent]

                if not include_invalid:
                    query += " AND valid_until IS NULL"

                if relation_type:
                    query += " AND relation_type = ?"
                    params.append(relation_type)

                cursor.execute(query, params)
                out_edges = cursor.fetchall()

                # 查找入边
                query2 = """
                    SELECT * FROM edges
                    WHERE target_entity = ?
                """
                params2 = [ent]

                if not include_invalid:
                    query2 += " AND valid_until IS NULL"

                if relation_type:
                    query2 += " AND relation_type = ?"
                    params2.append(relation_type)

                cursor.execute(query2, params2)
                in_edges = cursor.fetchall()

                for row in out_edges:
                    neighbor = row[2]  # target_entity
                    if neighbor not in visited:
                        visited.add(neighbor)
                        next_level.append(neighbor)
                        edge = self._row_to_edge(row)
                        node = GraphNode(entity=neighbor, edges=[edge])
                        all_nodes.append(node)

                for row in in_edges:
                    neighbor = row[1]  # source_entity
                    if neighbor not in visited:
                        visited.add(neighbor)
                        next_level.append(neighbor)
                        edge = self._row_to_edge(row)
                        node = GraphNode(entity=neighbor, edges=[edge])
                        all_nodes.append(node)

            current_level = next_level

        conn.close()
        return all_nodes

    def find_path(self, source: str, target: str, max_depth: int = 3) -> Optional[List[str]]:
        """
        查找两个实体间的路径 (BFS)

        Returns:
            路径列表 [source, ..., target] 或 None
        """
        if source == target:
            return [source]

        conn = self._db_factory()
        cursor = conn.cursor()

        visited = {source}
        queue = [(source, [source])]

        while queue:
            current, path = queue.pop(0)
            if len(path) > max_depth + 1:
                break

            # 出边
            cursor.execute("""
                SELECT target_entity FROM edges
                WHERE source_entity = ? AND valid_until IS NULL
            """, (current,))
            for (neighbor,) in cursor.fetchall():
                if neighbor == target:
                    conn.close()
                    return path + [neighbor]
                if neighbor not in visited:
                    visited.add(neighbor)
                    queue.append((neighbor, path + [neighbor]))

            # 入边
            cursor.execute("""
                SELECT source_entity FROM edges
                WHERE target_entity = ? AND valid_until IS NULL
            """, (current,))
            for (neighbor,) in cursor.fetchall():
                if neighbor == target:
                    conn.close()
                    return path + [neighbor]
                if neighbor not in visited:
                    visited.add(neighbor)
                    queue.append((neighbor, path + [neighbor]))

        conn.close()
        return None

    def get_temporal_state(self, entity: str, at_time: str) -> List[Edge]:
        """
        获取实体在特定时间点的关系状态

        Args:
            entity: 实体名
            at_time: 时间点 (ISO格式)

        Returns:
            在该时间点有效的所有边
        """
        conn = self._db_factory()
        cursor = conn.cursor()

        cursor.execute("""
            SELECT * FROM edges
            WHERE (source_entity = ? OR target_entity = ?)
            AND valid_from <= ?
            AND (valid_until IS NULL OR valid_until > ?)
        """, (entity, entity, at_time, at_time))

        edges = [self._row_to_edge(row) for row in cursor.fetchall()]
        conn.close()
        return edges

    def get_entity_relations(self, entity: str) -> Dict[str, List[str]]:
        """
        获取实体的所有关系, 按关系类型分组

        Returns:
            {relation_type: [related_entities]}
        """
        conn = self._db_factory()
        cursor = conn.cursor()

        relations: Dict[str, List[str]] = {}

        cursor.execute("""
            SELECT relation_type, target_entity FROM edges
            WHERE source_entity = ? AND valid_until IS NULL
        """, (entity,))
        for rel, target in cursor.fetchall():
            relations.setdefault(rel, []).append(target)

        cursor.execute("""
            SELECT relation_type, source_entity FROM edges
            WHERE target_entity = ? AND valid_until IS NULL
        """, (entity,))
        for rel, source in cursor.fetchall():
            relations.setdefault(f"inv_{rel}", []).append(source)

        conn.close()
        return relations

    def extract_entities_from_text(self, text: str, known_entities: List[str] = None) -> List[Tuple[str, str, str]]:
        """
        从文本中提取实体关系三元组 (基于规则, 不依赖LLM)

        Args:
            text: 输入文本
            known_entities: 已知实体列表

        Returns:
            [(source, relation, target), ...]
        """
        if not known_entities:
            return []

        triples = []
        text_lower = text.lower()

        # 基于共现的简单关系抽取
        found_entities = []
        for entity in known_entities:
            if entity.lower() in text_lower:
                found_entities.append(entity)

        # 共现实体间建立 related_to 关系
        for i, e1 in enumerate(found_entities):
            for e2 in found_entities[i+1:]:
                triples.append((e1, "related_to", e2))

        return triples

    def stats(self) -> Dict[str, Any]:
        """图谱统计"""
        conn = self._db_factory()
        cursor = conn.cursor()

        cursor.execute("SELECT COUNT(*) FROM edges WHERE valid_until IS NULL")
        active_edges = cursor.fetchone()[0]

        cursor.execute("SELECT COUNT(*) FROM edges WHERE valid_until IS NOT NULL")
        invalid_edges = cursor.fetchone()[0]

        cursor.execute("""
            SELECT COUNT(DISTINCT entity) FROM (
                SELECT source_entity AS entity FROM edges
                UNION
                SELECT target_entity AS entity FROM edges
            )
        """)
        total_entities = cursor.fetchone()[0]

        cursor.execute("""
            SELECT relation_type, COUNT(*) FROM edges
            WHERE valid_until IS NULL
            GROUP BY relation_type
        """)
        relation_counts = dict(cursor.fetchall())

        conn.close()

        return {
            "active_edges": active_edges,
            "invalid_edges": invalid_edges,
            "total_entities": total_entities,
            "relation_types": relation_counts
        }

    def _row_to_edge(self, row) -> Edge:
        """将数据库行转换为 Edge 对象"""
        return Edge(
            id=row[0],
            source_entity=row[1],
            target_entity=row[2],
            relation_type=row[3],
            weight=row[4],
            valid_from=row[5],
            valid_until=row[6],
            source_fact_id=row[7],
            created_at=row[8],
            metadata=json.loads(row[9]) if row[9] else None
        )
