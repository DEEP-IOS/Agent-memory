"""
AgentMemory - Persistent Memory for AI Agents
Enhanced with vector search, knowledge graph, and cognitive features.
"""

from .memory import AgentMemory, Fact, Lesson, Entity, get_memory

# 尝试导出增强组件 (可选)
try:
    from .enhanced_memory import EnhancedAgentMemory, get_enhanced_memory
    from .vector_engine import VectorEngine
    from .lite_graph import LiteGraph
except ImportError:
    EnhancedAgentMemory = None
    get_enhanced_memory = None
    VectorEngine = None
    LiteGraph = None

__version__ = "2.0.0"
__all__ = [
    "AgentMemory", "Fact", "Lesson", "Entity", "get_memory",
    "EnhancedAgentMemory", "get_enhanced_memory",
    "VectorEngine", "LiteGraph",
]
