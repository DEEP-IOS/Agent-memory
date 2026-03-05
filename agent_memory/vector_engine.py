"""
VectorEngine - 轻量级向量检索引擎

支持双模式嵌入:
- API模式: 调用 DashScope text-embedding-v3
- 本地模式: 调用 sentence-transformers (备选)

不引入外部向量数据库依赖, 使用 SQLite + numpy 实现
"""

import json
import os
import struct
import hashlib
from typing import List, Optional, Tuple, Dict, Any
from functools import lru_cache
from datetime import datetime, timezone


def _lazy_numpy():
    """延迟导入 numpy"""
    try:
        import numpy as np
        return np
    except ImportError:
        return None


class VectorEngine:
    """轻量级向量检索引擎, 无外部向量数据库依赖"""

    def __init__(self, db_connection_factory, embedding_provider: str = "api",
                 api_key: str = None, api_base: str = None,
                 model: str = "text-embedding-v3", dimensions: int = 1024):
        """
        初始化向量引擎

        Args:
            db_connection_factory: 返回 SQLite connection 的可调用对象
            embedding_provider: "api" 或 "local"
            api_key: API 密钥 (API模式)
            api_base: API 基础URL
            model: 嵌入模型名称
            dimensions: 嵌入维度
        """
        self._db_factory = db_connection_factory
        self.provider = embedding_provider
        self.api_key = api_key or os.environ.get("EMBEDDING_API_KEY")
        self.api_base = api_base or os.environ.get(
            "EMBEDDING_API_BASE",
            "https://dashscope.aliyuncs.com/compatible-mode/v1"
        )
        self.model = model
        self.dimensions = dimensions
        self._cache: Dict[str, List[float]] = {}
        self._init_table()

    def _init_table(self):
        """创建嵌入存储表"""
        conn = self._db_factory()
        cursor = conn.cursor()
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS embeddings (
                fact_id TEXT PRIMARY KEY,
                vector BLOB NOT NULL,
                model TEXT DEFAULT 'default',
                dimensions INTEGER NOT NULL,
                created_at TEXT NOT NULL
            )
        """)
        conn.commit()
        conn.close()

    def _content_hash(self, text: str) -> str:
        """生成内容哈希用于缓存"""
        return hashlib.md5(text.encode()).hexdigest()

    def embed(self, text: str) -> Optional[List[float]]:
        """
        生成文本嵌入向量

        Args:
            text: 要嵌入的文本

        Returns:
            嵌入向量 (float列表) 或 None
        """
        cache_key = self._content_hash(text)
        if cache_key in self._cache:
            return self._cache[cache_key]

        vector = None
        if self.provider == "api":
            vector = self._embed_api(text)
        elif self.provider == "local":
            vector = self._embed_local(text)

        if vector:
            self._cache[cache_key] = vector
            # 限制缓存大小
            if len(self._cache) > 1000:
                # 删除最早的一半
                keys = list(self._cache.keys())
                for k in keys[:500]:
                    del self._cache[k]

        return vector

    def _embed_api(self, text: str) -> Optional[List[float]]:
        """调用 API 生成嵌入"""
        # 快速失败: 没有 API key 直接返回 None
        if not self.api_key:
            return None

        try:
            import httpx
            response = httpx.post(
                f"{self.api_base}/embeddings",
                headers={
                    "Authorization": f"Bearer {self.api_key}",
                    "Content-Type": "application/json"
                },
                json={
                    "model": self.model,
                    "input": text,
                    "dimensions": self.dimensions,
                    "encoding_format": "float"
                },
                timeout=10.0  # 从 30s 缩短到 10s
            )
            if response.status_code == 200:
                data = response.json()
                return data["data"][0]["embedding"]
        except Exception:
            pass
        return None

    def _embed_local(self, text: str) -> Optional[List[float]]:
        """使用本地模型生成嵌入"""
        try:
            from sentence_transformers import SentenceTransformer
            if not hasattr(self, '_local_model'):
                self._local_model = SentenceTransformer('all-MiniLM-L6-v2')
            embedding = self._local_model.encode(text)
            return embedding.tolist()
        except Exception:
            pass
        return None

    def store_embedding(self, fact_id: str, vector: List[float]):
        """存储嵌入到数据库"""
        np = _lazy_numpy()
        if np is None:
            # 无 numpy 时用 struct 序列化
            blob = struct.pack(f'{len(vector)}f', *vector)
        else:
            blob = np.array(vector, dtype=np.float32).tobytes()

        conn = self._db_factory()
        cursor = conn.cursor()
        cursor.execute("""
            INSERT OR REPLACE INTO embeddings (fact_id, vector, model, dimensions, created_at)
            VALUES (?, ?, ?, ?, ?)
        """, (fact_id, blob, self.model, len(vector), datetime.now(timezone.utc).isoformat()))
        conn.commit()
        conn.close()

    def load_embedding(self, fact_id: str) -> Optional[List[float]]:
        """从数据库加载嵌入"""
        conn = self._db_factory()
        cursor = conn.cursor()
        cursor.execute("SELECT vector, dimensions FROM embeddings WHERE fact_id = ?", (fact_id,))
        row = cursor.fetchone()
        conn.close()

        if not row:
            return None

        blob, dims = row
        np = _lazy_numpy()
        if np is not None:
            return np.frombuffer(blob, dtype=np.float32).tolist()
        else:
            return list(struct.unpack(f'{dims}f', blob))

    def search_similar(self, query_vector: List[float], top_k: int = 10,
                       exclude_ids: List[str] = None) -> List[Tuple[str, float]]:
        """
        搜索相似向量

        Args:
            query_vector: 查询向量
            top_k: 返回数量
            exclude_ids: 排除的fact_id列表

        Returns:
            [(fact_id, similarity_score), ...] 降序排列
        """
        np = _lazy_numpy()
        conn = self._db_factory()
        cursor = conn.cursor()
        cursor.execute("SELECT fact_id, vector, dimensions FROM embeddings")
        rows = cursor.fetchall()
        conn.close()

        if not rows:
            return []

        exclude_set = set(exclude_ids or [])
        results = []

        if np is not None:
            query = np.array(query_vector, dtype=np.float32)
            query_norm = np.linalg.norm(query)
            if query_norm == 0:
                return []

            for fact_id, blob, dims in rows:
                if fact_id in exclude_set:
                    continue
                vec = np.frombuffer(blob, dtype=np.float32)
                vec_norm = np.linalg.norm(vec)
                if vec_norm == 0:
                    continue
                similarity = float(np.dot(query, vec) / (query_norm * vec_norm))
                results.append((fact_id, similarity))
        else:
            # 纯 Python 余弦相似度
            q_norm = sum(x*x for x in query_vector) ** 0.5
            if q_norm == 0:
                return []

            for fact_id, blob, dims in rows:
                if fact_id in exclude_set:
                    continue
                vec = list(struct.unpack(f'{dims}f', blob))
                v_norm = sum(x*x for x in vec) ** 0.5
                if v_norm == 0:
                    continue
                dot = sum(a*b for a, b in zip(query_vector, vec))
                similarity = dot / (q_norm * v_norm)
                results.append((fact_id, similarity))

        results.sort(key=lambda x: x[1], reverse=True)
        return results[:top_k]

    def delete_embedding(self, fact_id: str):
        """删除嵌入"""
        conn = self._db_factory()
        cursor = conn.cursor()
        cursor.execute("DELETE FROM embeddings WHERE fact_id = ?", (fact_id,))
        conn.commit()
        conn.close()

    def stats(self) -> Dict[str, Any]:
        """获取向量引擎统计"""
        conn = self._db_factory()
        cursor = conn.cursor()
        cursor.execute("SELECT COUNT(*) FROM embeddings")
        count = cursor.fetchone()[0]
        cursor.execute("SELECT dimensions FROM embeddings LIMIT 1")
        row = cursor.fetchone()
        dims = row[0] if row else 0
        conn.close()
        return {
            "total_embeddings": count,
            "dimensions": dims,
            "model": self.model,
            "cache_size": len(self._cache)
        }
