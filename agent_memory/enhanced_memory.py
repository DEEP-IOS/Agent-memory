"""
EnhancedAgentMemory - 增强型记忆系统

正确继承自原始 AgentMemory, 保证:
1. 所有原始 API 签名和返回类型 100% 不变
2. 9 个未修改方法直接继承 (get_fact, list_facts, supersede, forget,
   get_entity, list_entities, link_fact_to_entity, update_entity, apply_lesson)
3. 6 个方法覆写增强 (remember, recall, forget_stale, track_entity, stats, export_json)
4. 新增 5 个方法 (reflect, add_procedure, get_procedures, get_working_memory, get_graph_context)
5. 所有增强行为包裹在 try/except 中, 失败时静默降级到原始行为
"""

import sqlite3
import json
import math
import hashlib
from datetime import datetime, timedelta, timezone
from typing import Optional, List, Dict, Any, Tuple
from pathlib import Path
from dataclasses import dataclass, asdict, field

# Import base module
from .memory import AgentMemory, Fact, Lesson, Entity

# Import enhancement components
try:
    from .vector_engine import VectorEngine
    from .lite_graph import LiteGraph
except ImportError:
    VectorEngine = None
    LiteGraph = None


# ==================== 新增数据类 ====================

@dataclass
class Reflection:
    """记忆反思 - 从原始记忆中合成的高层洞察"""
    id: str
    content: str
    source_fact_ids: List[str]
    reflection_level: int = 1
    importance: float = 0.5
    created_at: str = ""
    last_accessed: str = ""
    access_count: int = 0


@dataclass
class Procedure:
    """程序性记忆 - 学习到的工作流/模式"""
    id: str
    name: str
    description: str
    steps: List[str]
    trigger_context: str = ""
    success_count: int = 0
    fail_count: int = 0
    last_used: Optional[str] = None
    created_at: str = ""
    updated_at: str = ""


# ==================== 核心类 ====================

class EnhancedAgentMemory(AgentMemory):
    """
    增强型记忆系统 - 继承自 AgentMemory

    继承的方法 (不做任何修改, 返回类型完全一致):
        get_fact(fact_id) -> Optional[Fact]
        list_facts(tags, limit, include_superseded) -> List[Fact]
        supersede(old_fact_id, new_content, **kwargs) -> str
        forget(fact_id) -> None
        get_entity(name, entity_type) -> Optional[Entity]
        list_entities(entity_type) -> List[Entity]
        link_fact_to_entity(entity_name, fact_id) -> None
        update_entity(name, entity_type, attributes) -> Optional[Entity]
        apply_lesson(lesson_id) -> None

    覆写增强的方法 (签名和返回类型不变):
        remember(...) -> str
        recall(query, ...) -> List[Fact]
        learn(...) -> str  (继承, 不覆写)
        get_lessons(...) -> List[Lesson]  (继承, 不覆写)
        forget_stale(days, min_access_count) -> int
        track_entity(name, entity_type, attributes) -> str
        stats() -> Dict[str, int]
        export_json() -> Dict

    新增方法:
        reflect(...) -> Optional[str]
        add_procedure(...) -> str
        get_procedures(...) -> List[Dict]
        get_working_memory(...) -> List[Fact]
        get_graph_context(...) -> Dict
    """

    def __init__(self, db_path: str = None, config: Dict = None):
        """
        初始化增强型记忆系统

        Args:
            db_path: SQLite 数据库路径 (传递给父类)
            config: 增强功能配置 (可选)
        """
        # 调用父类初始化 (创建原始表结构)
        super().__init__(db_path)

        self.config = config or {}

        # 初始化增强表结构 (全部新增, 不修改旧表)
        self._init_enhanced_db()

        # 初始化增强子组件
        self._vector_engine = None
        self._lite_graph = None
        self._init_components()

    def _init_enhanced_db(self):
        """初始化增强型表结构 (仅新增表, 绝不修改原始表)"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()

        # 反思表
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS reflections (
                id TEXT PRIMARY KEY,
                content TEXT NOT NULL,
                source_fact_ids TEXT NOT NULL,
                reflection_level INTEGER DEFAULT 1,
                importance REAL DEFAULT 0.5,
                created_at TEXT NOT NULL,
                last_accessed TEXT NOT NULL,
                access_count INTEGER DEFAULT 0
            )
        """)

        # 程序性记忆表
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS procedures (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                description TEXT NOT NULL,
                steps TEXT NOT NULL,
                trigger_context TEXT,
                success_count INTEGER DEFAULT 0,
                fail_count INTEGER DEFAULT 0,
                last_used TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
        """)

        # 变更日志表
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS memory_changelog (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                target_table TEXT NOT NULL,
                target_id TEXT NOT NULL,
                action TEXT NOT NULL,
                old_value TEXT,
                new_value TEXT,
                reason TEXT,
                timestamp TEXT NOT NULL
            )
        """)

        # 重要性评分缓存表
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS importance_scores (
                fact_id TEXT PRIMARY KEY,
                score REAL NOT NULL,
                method TEXT DEFAULT 'heuristic',
                computed_at TEXT NOT NULL
            )
        """)

        conn.commit()
        conn.close()

    def _init_components(self):
        """初始化向量引擎和知识图谱 (有一个失败不影响另一个)"""
        # 向量引擎
        if VectorEngine is not None:
            vector_config = self.config.get("vector", {})
            if vector_config.get("enabled", True):
                try:
                    self._vector_engine = VectorEngine(
                        db_connection_factory=lambda: sqlite3.connect(self.db_path),
                        embedding_provider=vector_config.get("provider", "api"),
                        api_key=vector_config.get("api_key"),
                        api_base=vector_config.get("api_base"),
                        model=vector_config.get("model", "text-embedding-v3"),
                        dimensions=vector_config.get("dimensions", 1024)
                    )
                except Exception:
                    self._vector_engine = None

        # 知识图谱
        if LiteGraph is not None:
            graph_config = self.config.get("graph", {})
            if graph_config.get("enabled", True):
                try:
                    self._lite_graph = LiteGraph(
                        db_connection_factory=lambda: sqlite3.connect(self.db_path)
                    )
                except Exception:
                    self._lite_graph = None

    def close(self):
        """清理资源, 关闭所有子组件的数据库连接缓存"""
        self._vector_engine = None
        self._lite_graph = None

    def __del__(self):
        """析构时清理"""
        try:
            self.close()
        except Exception:
            pass

    # ==================== 覆写方法 (返回类型不变) ====================

    def forget(self, fact_id: str):
        """
        永久删除事实 - 修复原始代码的 FTS 孤儿记录 bug

        增强: 同时清理 FTS 索引、向量嵌入、重要性评分
        """
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()

        # 获取 rowid 用于清理 FTS
        cursor.execute("SELECT rowid FROM facts WHERE id = ?", (fact_id,))
        row = cursor.fetchone()

        # 删除 facts 表记录
        cursor.execute("DELETE FROM facts WHERE id = ?", (fact_id,))

        # 清理 FTS 索引 (修复原始 bug: forget 后 rowid 重用导致约束冲突)
        if row:
            try:
                cursor.execute("DELETE FROM facts_fts WHERE rowid = ?", (row[0],))
            except Exception:
                pass

        # 清理重要性评分缓存
        try:
            cursor.execute("DELETE FROM importance_scores WHERE fact_id = ?", (fact_id,))
        except Exception:
            pass

        conn.commit()
        conn.close()

        # 清理向量嵌入
        if self._vector_engine:
            try:
                self._vector_engine.delete_embedding(fact_id)
            except Exception:
                pass

        # 记录变更
        self._log_change("facts", fact_id, "delete", None, None, reason="manual_forget")

    def remember(self, content: str, tags: List[str] = None,
                 source: str = "conversation", confidence: float = 1.0,
                 expires_in_days: int = None) -> str:
        """
        存储事实 - 调用父类方法, 然后执行增强操作

        返回: str (fact_id) - 与原始完全一致
        """
        # 调用原始 remember (处理 DB 插入 + FTS 索引)
        fact_id = super().remember(content, tags, source, confidence, expires_in_days)

        resolved_tags = tags or []

        # === 增强行为 (全部 try/except, 失败不影响核心功能) ===

        # 1. 自动向量嵌入
        if self._vector_engine:
            try:
                vector = self._vector_engine.embed(content)
                if vector:
                    self._vector_engine.store_embedding(fact_id, vector)
            except Exception:
                pass

        # 2. 自动知识图谱关系抽取
        if self._lite_graph:
            try:
                self._auto_extract_relations(fact_id, content, resolved_tags)
            except Exception:
                pass

        # 3. 记录变更日志
        self._log_change("facts", fact_id, "create", None,
                         {"content": content, "tags": resolved_tags})

        # 4. 计算重要性评分
        self._compute_importance(fact_id, content, resolved_tags)

        return fact_id

    def recall(self, query: str, limit: int = 10,
               tags: List[str] = None, min_confidence: float = 0,
               hybrid: bool = True) -> List[Fact]:
        """
        搜索相关事实 - 支持混合检索模式

        返回: List[Fact] - 与原始完全一致的 Fact 数据类对象列表

        新增参数:
            hybrid: 是否使用混合检索 (默认True, 向量+FTS+图谱)
        """
        # 如果没有向量引擎或关闭混合模式, 走原始 FTS 检索
        if not hybrid or not self._vector_engine:
            results = super().recall(query, limit, tags, min_confidence)
            if not results:
                # FTS 对中文等非拉丁文字支持差, 降级到 LIKE 检索
                results = self._like_recall(query, limit, tags, min_confidence)
            return results

        # 混合检索
        try:
            return self._hybrid_recall(query, limit, tags, min_confidence)
        except Exception:
            # 混合检索出错时, 降级到原始 FTS
            results = super().recall(query, limit, tags, min_confidence)
            if not results:
                results = self._like_recall(query, limit, tags, min_confidence)
            return results

    def _like_recall(self, query: str, limit: int,
                     tags: List[str], min_confidence: float) -> List[Fact]:
        """LIKE 后备检索 - 当 FTS5 不支持的语言 (中文/日文等) 使用"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()

        try:
            cursor.execute("""
                SELECT * FROM facts
                WHERE (content LIKE ? OR tags LIKE ?)
                AND confidence >= ?
                AND (expires_at IS NULL OR expires_at > ?)
                AND superseded_by IS NULL
                LIMIT ?
            """, (f"%{query}%", f"%{query}%", min_confidence,
                  self._now(), limit))

            rows = cursor.fetchall()
            facts = []

            for row in rows:
                fact = Fact(
                    id=row[0], content=row[1], tags=json.loads(row[2] or "[]"),
                    source=row[3], confidence=row[4], created_at=row[5],
                    last_accessed=row[6], access_count=row[7],
                    expires_at=row[8], superseded_by=row[9]
                )
                if tags and not all(t in fact.tags for t in tags):
                    continue
                facts.append(fact)

                # 更新访问统计
                cursor.execute("""
                    UPDATE facts SET last_accessed = ?, access_count = access_count + 1
                    WHERE id = ?
                """, (self._now(), fact.id))

            conn.commit()
            conn.close()
            return facts
        except Exception:
            conn.close()
            return []

    def _hybrid_recall(self, query: str, limit: int,
                       tags: List[str], min_confidence: float) -> List[Fact]:
        """
        混合检索: 语义 + 关键词 + 图谱

        返回 List[Fact] 保持与原始 recall() 一致的返回类型
        """
        # 收集候选 fact_id 及其各维度分数
        # { fact_id: {"semantic": float, "keyword": float, "graph": float} }
        candidates: Dict[str, Dict[str, float]] = {}

        # 1. 语义检索 (向量相似度)
        if self._vector_engine:
            try:
                query_vector = self._vector_engine.embed(query)
                if query_vector:
                    semantic_hits = self._vector_engine.search_similar(
                        query_vector, top_k=limit * 3
                    )
                    for fact_id, sim_score in semantic_hits:
                        if fact_id not in candidates:
                            candidates[fact_id] = {}
                        candidates[fact_id]["semantic"] = max(0.0, sim_score)
            except Exception:
                pass

        # 2. 关键词检索 (FTS + LIKE 后备)
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        fts_found = False
        try:
            cursor.execute("""
                SELECT f.id, fts.rank FROM facts f
                JOIN facts_fts fts ON f.rowid = fts.rowid
                WHERE facts_fts MATCH ?
                AND f.confidence >= ?
                AND (f.expires_at IS NULL OR f.expires_at > ?)
                AND f.superseded_by IS NULL
                LIMIT ?
            """, (query, min_confidence, self._now(), limit * 3))

            rows = cursor.fetchall()
            if rows:
                fts_found = True
                for fact_id, rank in rows:
                    if fact_id not in candidates:
                        candidates[fact_id] = {}
                    # FTS rank 是负数, 越小越相关, 归一化到 0-1
                    candidates[fact_id]["keyword"] = min(1.0, max(0.0, -rank / 10.0))
        except Exception:
            pass

        # LIKE 后备: FTS 对非拉丁文字 (中文/日文/韩文) 支持差, 用 LIKE 补充
        if not fts_found:
            try:
                cursor.execute("""
                    SELECT id FROM facts
                    WHERE (content LIKE ? OR tags LIKE ?)
                    AND confidence >= ?
                    AND (expires_at IS NULL OR expires_at > ?)
                    AND superseded_by IS NULL
                    LIMIT ?
                """, (f"%{query}%", f"%{query}%", min_confidence,
                      self._now(), limit * 3))

                for (fact_id,) in cursor.fetchall():
                    if fact_id not in candidates:
                        candidates[fact_id] = {}
                    candidates[fact_id]["keyword"] = 0.6  # LIKE 匹配给固定分
            except Exception:
                pass

        conn.close()

        # 3. 图谱检索 (关联实体)
        if self._lite_graph:
            try:
                graph_results = self._graph_based_recall(query)
                for fact_id, score in graph_results:
                    if fact_id not in candidates:
                        candidates[fact_id] = {}
                    candidates[fact_id]["graph"] = score
            except Exception:
                pass

        if not candidates:
            # 没有候选, 降级到原始检索
            return super().recall(query, limit, tags, min_confidence)

        # 4. 为每个候选加载元数据并计算融合分数
        scored_ids: List[Tuple[str, float]] = []

        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()

        for fact_id, scores in candidates.items():
            semantic = scores.get("semantic", 0.0)
            keyword = scores.get("keyword", 0.0)
            graph = scores.get("graph", 0.0)

            # 新鲜度评分
            recency = 0.5
            try:
                cursor.execute("SELECT created_at FROM facts WHERE id = ?", (fact_id,))
                row = cursor.fetchone()
                if row and row[0]:
                    created = datetime.fromisoformat(row[0].replace("+00:00", "+00:00"))
                    if created.tzinfo is None:
                        age_days = (datetime.now(timezone.utc).replace(tzinfo=None) - created).total_seconds() / 86400
                    else:
                        age_days = (datetime.now(timezone.utc) - created).total_seconds() / 86400
                    recency = math.exp(-0.1 * max(0, age_days))
            except Exception:
                pass

            # 重要性评分
            importance = 0.5
            try:
                cursor.execute("SELECT score FROM importance_scores WHERE fact_id = ?", (fact_id,))
                row = cursor.fetchone()
                if row:
                    importance = row[0]
            except Exception:
                pass

            # 多信号融合 (权重: 语义35%, 关键词25%, 图谱15%, 新鲜度15%, 重要性10%)
            final_score = (
                0.35 * semantic +
                0.25 * keyword +
                0.15 * graph +
                0.15 * recency +
                0.10 * importance
            )
            scored_ids.append((fact_id, final_score))

        conn.close()

        # 5. 按融合分数排序
        scored_ids.sort(key=lambda x: x[1], reverse=True)

        # 6. 使用继承的 get_fact() 获取完整 Fact 对象 (保证返回类型一致)
        results: List[Fact] = []
        for fact_id, _ in scored_ids:
            if len(results) >= limit:
                break
            fact = self.get_fact(fact_id)
            if fact is None:
                continue
            # 标签过滤
            if tags and not all(t in fact.tags for t in tags):
                continue
            results.append(fact)

        # 7. 更新访问统计
        if results:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            for fact in results:
                cursor.execute("""
                    UPDATE facts SET last_accessed = ?, access_count = access_count + 1
                    WHERE id = ?
                """, (self._now(), fact.id))
            conn.commit()
            conn.close()

        return results

    def _graph_based_recall(self, query: str) -> List[Tuple[str, float]]:
        """基于图谱的检索: 找到查询中的实体, 返回关联的事实ID"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        cursor.execute("SELECT name FROM entities")
        known_entities = [row[0] for row in cursor.fetchall()]
        conn.close()

        if not known_entities:
            return []

        query_lower = query.lower()
        matched = [e for e in known_entities if e.lower() in query_lower]
        if not matched:
            return []

        related: List[Tuple[str, float]] = []

        # 从图谱邻居中获取事实ID
        for entity in matched:
            try:
                neighbors = self._lite_graph.get_neighbors(entity, depth=1)
                for node in neighbors:
                    if node.edges:
                        for edge in node.edges:
                            if edge.source_fact_id:
                                related.append((edge.source_fact_id, edge.weight * 0.5))
            except Exception:
                pass

        # 从实体直接关联的事实中获取
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        for entity in matched:
            try:
                cursor.execute("SELECT fact_ids FROM entities WHERE name = ?", (entity,))
                row = cursor.fetchone()
                if row and row[0]:
                    for fid in json.loads(row[0]):
                        related.append((fid, 0.8))
            except Exception:
                pass
        conn.close()

        return related

    def forget_stale(self, days: int = 30, min_access_count: int = 1) -> int:
        """
        清理陈旧记忆 - 增加重要性保护

        增强: 高重要性 (>=0.7) 的记忆不会被清理
        返回: int (删除数量) - 与原始一致
        """
        cutoff = (datetime.now(timezone.utc) - timedelta(days=days)).isoformat()

        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()

        # 获取候选 (排除高重要性记忆)
        cursor.execute("""
            SELECT f.id, f.rowid FROM facts f
            LEFT JOIN importance_scores i ON f.id = i.fact_id
            WHERE f.last_accessed < ?
            AND f.access_count <= ?
            AND f.superseded_by IS NULL
            AND (i.score IS NULL OR i.score < 0.7)
        """, (cutoff, min_access_count))

        candidates = cursor.fetchall()

        if not candidates:
            conn.close()
            return 0

        # 在同一个连接中完成所有删除 (避免嵌套连接死锁)
        deleted = 0
        deleted_ids = []
        for fact_id, rowid in candidates:
            cursor.execute("DELETE FROM facts WHERE id = ?", (fact_id,))
            deleted += cursor.rowcount
            deleted_ids.append(fact_id)

            # 清理 FTS 孤儿记录
            try:
                cursor.execute("DELETE FROM facts_fts WHERE rowid = ?", (rowid,))
            except Exception:
                pass

            # 清理重要性评分
            try:
                cursor.execute("DELETE FROM importance_scores WHERE fact_id = ?", (fact_id,))
            except Exception:
                pass

            # 在同一连接中写变更日志
            try:
                cursor.execute("""
                    INSERT INTO memory_changelog (target_table, target_id, action,
                                                  reason, timestamp)
                    VALUES ('facts', ?, 'delete', 'stale_cleanup', ?)
                """, (fact_id, self._now()))
            except Exception:
                pass

        conn.commit()
        conn.close()

        # 连接关闭后, 安全地清理向量嵌入 (用自己的连接)
        if self._vector_engine and deleted_ids:
            for fact_id in deleted_ids:
                try:
                    self._vector_engine.delete_embedding(fact_id)
                except Exception:
                    pass

        return deleted

    def track_entity(self, name: str, entity_type: str,
                     attributes: Dict[str, Any] = None) -> str:
        """
        追踪实体 - 调用父类方法, 然后自动创建图谱关系

        返回: str (entity_id) - 与原始一致
        """
        # 调用原始 track_entity
        entity_id = super().track_entity(name, entity_type, attributes)

        # 增强: 自动创建图谱边
        if self._lite_graph:
            try:
                self._lite_graph.add_edge(
                    source=name, target=entity_type,
                    relation_type="is_a", source_fact_id=entity_id
                )
                if attributes:
                    for attr_key, attr_val in attributes.items():
                        if isinstance(attr_val, str) and len(attr_val) < 100:
                            self._lite_graph.add_edge(
                                source=name, target=str(attr_val),
                                relation_type=f"has_{attr_key}",
                                source_fact_id=entity_id
                            )
            except Exception:
                pass

        return entity_id

    def stats(self) -> Dict[str, int]:
        """
        获取记忆统计 - 扩展原始统计, 新增增强模块统计

        返回: Dict - 兼容原始键, 新增额外键
        """
        # 获取原始统计
        base = super().stats()

        # 添加增强统计
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()

        try:
            cursor.execute("SELECT COUNT(*) FROM reflections")
            base["reflections"] = cursor.fetchone()[0]
        except Exception:
            base["reflections"] = 0

        try:
            cursor.execute("SELECT COUNT(*) FROM procedures")
            base["procedures"] = cursor.fetchone()[0]
        except Exception:
            base["procedures"] = 0

        conn.close()

        # 添加子组件统计
        if self._vector_engine:
            try:
                base["vector_engine"] = self._vector_engine.stats()
            except Exception:
                pass

        if self._lite_graph:
            try:
                base["knowledge_graph"] = self._lite_graph.stats()
            except Exception:
                pass

        return base

    def export_json(self) -> Dict:
        """
        导出所有记忆 - 扩展原始导出, 包含增强数据

        返回: Dict - 兼容原始键 (exported_at, facts, lessons, entities), 新增键
        """
        # 获取原始导出
        base = super().export_json()

        # 添加增强数据
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()

        try:
            cursor.execute("SELECT * FROM reflections")
            base["reflections"] = [
                {"id": r[0], "content": r[1],
                 "source_fact_ids": json.loads(r[2]),
                 "reflection_level": r[3], "importance": r[4],
                 "created_at": r[5]}
                for r in cursor.fetchall()
            ]
        except Exception:
            base["reflections"] = []

        try:
            cursor.execute("SELECT * FROM procedures")
            base["procedures"] = [
                {"id": r[0], "name": r[1], "description": r[2],
                 "steps": json.loads(r[3]), "trigger_context": r[4],
                 "success_count": r[5], "fail_count": r[6]}
                for r in cursor.fetchall()
            ]
        except Exception:
            base["procedures"] = []

        conn.close()

        base["version"] = "2.0-enhanced"
        base["stats"] = self.stats()

        return base

    # ==================== 新增方法 ====================

    def reflect(self, fact_ids: List[str] = None, max_facts: int = 20) -> Optional[str]:
        """
        对最近的记忆进行反思, 生成高层洞察

        Args:
            fact_ids: 要反思的事实ID列表 (None=最近N条)
            max_facts: 最多处理的事实数

        Returns:
            反思摘要字符串, 或 None
        """
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()

        if fact_ids:
            placeholders = ",".join("?" * len(fact_ids))
            cursor.execute(f"""
                SELECT id, content, tags FROM facts
                WHERE id IN ({placeholders})
                AND superseded_by IS NULL
            """, fact_ids)
        else:
            cursor.execute("""
                SELECT id, content, tags FROM facts
                WHERE superseded_by IS NULL
                ORDER BY created_at DESC
                LIMIT ?
            """, (max_facts,))

        facts = cursor.fetchall()
        conn.close()

        if not facts:
            return None

        fact_id_list = [f[0] for f in facts]

        # 规则式反思 (不依赖外部 LLM)
        all_tags = list(set(
            tag for f in facts
            for tag in json.loads(f[2] or "[]")
        ))
        summary = f"基于 {len(facts)} 条记忆的反思:\n"
        if all_tags:
            summary += "涉及主题: " + ", ".join(all_tags[:10])

        # 存储反思
        reflection_id = self._generate_id(summary)
        now = self._now()

        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        cursor.execute("""
            INSERT INTO reflections (id, content, source_fact_ids,
                                    reflection_level, importance, created_at, last_accessed)
            VALUES (?, ?, ?, 1, 0.5, ?, ?)
        """, (reflection_id, summary, json.dumps(fact_id_list), now, now))
        conn.commit()
        conn.close()

        return summary

    def add_procedure(self, name: str, description: str,
                      steps: List[str], trigger_context: str = "") -> str:
        """添加程序性记忆 (学习到的工作流)"""
        proc_id = self._generate_id(name)
        now = self._now()

        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()

        cursor.execute("SELECT id FROM procedures WHERE name = ?", (name,))
        existing = cursor.fetchone()

        if existing:
            cursor.execute("""
                UPDATE procedures SET description = ?, steps = ?,
                trigger_context = ?, updated_at = ?
                WHERE name = ?
            """, (description, json.dumps(steps), trigger_context, now, name))
            proc_id = existing[0]
        else:
            cursor.execute("""
                INSERT INTO procedures (id, name, description, steps,
                                       trigger_context, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
            """, (proc_id, name, description, json.dumps(steps),
                  trigger_context, now, now))

        conn.commit()
        conn.close()
        return proc_id

    def get_procedures(self, context: str = None, limit: int = 5) -> List[Dict]:
        """检索程序性记忆"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()

        if context:
            cursor.execute("""
                SELECT * FROM procedures
                WHERE trigger_context LIKE ? OR description LIKE ?
                ORDER BY success_count DESC
                LIMIT ?
            """, (f"%{context}%", f"%{context}%", limit))
        else:
            cursor.execute("""
                SELECT * FROM procedures
                ORDER BY updated_at DESC
                LIMIT ?
            """, (limit,))

        rows = cursor.fetchall()
        conn.close()

        return [
            {"id": r[0], "name": r[1], "description": r[2],
             "steps": json.loads(r[3]), "trigger_context": r[4],
             "success_count": r[5], "fail_count": r[6],
             "last_used": r[7]}
            for r in rows
        ]

    def get_working_memory(self, query: str, max_slots: int = 9) -> List[Fact]:
        """
        获取工作记忆 (Miller定律 7+-2 容量限制)

        Args:
            query: 当前查询/上下文
            max_slots: 最大槽位数 (默认 9)

        Returns:
            List[Fact] - 优先级最高的 Fact 对象列表
        """
        return self.recall(query, limit=max_slots, hybrid=True)

    def get_graph_context(self, entity: str, depth: int = 1) -> Dict:
        """获取实体的图谱上下文"""
        if not self._lite_graph:
            return {"entity": entity, "neighbors": [], "relations": {}}

        try:
            neighbors = self._lite_graph.get_neighbors(entity, depth=depth)
            relations = self._lite_graph.get_entity_relations(entity)

            return {
                "entity": entity,
                "neighbors": [
                    {"entity": n.entity, "edges": [
                        {"relation": e.relation_type, "weight": e.weight}
                        for e in (n.edges or [])
                    ]}
                    for n in neighbors
                ],
                "relations": relations
            }
        except Exception:
            return {"entity": entity, "neighbors": [], "relations": {}}

    # ==================== 内部增强方法 ====================

    def _auto_extract_relations(self, fact_id: str, content: str,
                                tags: List[str]):
        """从事实内容自动抽取图谱关系"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        cursor.execute("SELECT name FROM entities")
        known_entities = [row[0] for row in cursor.fetchall()]
        conn.close()

        if not known_entities:
            return

        triples = self._lite_graph.extract_entities_from_text(
            content, known_entities
        )

        for source, relation, target in triples:
            self._lite_graph.add_edge(
                source=source, target=target,
                relation_type=relation, source_fact_id=fact_id
            )

    def _compute_importance(self, fact_id: str, content: str,
                            tags: List[str]):
        """计算记忆重要性评分 (启发式)"""
        score = 0.5

        high_importance_keywords = [
            "偏好", "preference", "总是", "always", "永远", "never",
            "不要", "禁止", "决定", "decided", "重要", "important",
            "密码", "密钥", "key", "token", "规则", "rule",
            "约束", "constraint", "必须", "must"
        ]
        content_lower = content.lower()
        for kw in high_importance_keywords:
            if kw in content_lower:
                score += 0.1

        important_tags = ["preference", "decision", "rule", "constraint",
                          "identity", "security"]
        for tag in tags:
            if tag.lower() in important_tags:
                score += 0.1

        score = min(1.0, score)

        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            cursor.execute("""
                INSERT OR REPLACE INTO importance_scores (fact_id, score, method, computed_at)
                VALUES (?, ?, 'heuristic', ?)
            """, (fact_id, score, self._now()))
            conn.commit()
            conn.close()
        except Exception:
            pass

    def _log_change(self, table: str, target_id: str, action: str,
                    old_value: Any = None, new_value: Any = None,
                    reason: str = ""):
        """记录变更日志"""
        try:
            conn = sqlite3.connect(self.db_path)
            cursor = conn.cursor()
            cursor.execute("""
                INSERT INTO memory_changelog (target_table, target_id, action,
                                             old_value, new_value, reason, timestamp)
                VALUES (?, ?, ?, ?, ?, ?, ?)
            """, (table, target_id, action,
                  json.dumps(old_value) if old_value else None,
                  json.dumps(new_value) if new_value else None,
                  reason, self._now()))
            conn.commit()
            conn.close()
        except Exception:
            pass


# ==================== 便捷函数 ====================

def get_enhanced_memory(db_path: str = None, config: Dict = None) -> EnhancedAgentMemory:
    """获取增强型记忆实例"""
    return EnhancedAgentMemory(db_path, config)
