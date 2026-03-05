# AgentMemory

[中文文档](README_CN.md)

**Persistent Memory for AI Agents**

[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)
[![Python 3.8+](https://img.shields.io/badge/python-3.8+-blue.svg)](https://www.python.org/downloads/)

Every AI agent session starts fresh. Previous context is lost, lessons are forgotten, and users repeat themselves. AgentMemory solves this by providing a lightweight, zero-dependency persistent memory layer that any agent can use to remember, learn, and evolve across sessions.

## Features

### Core (v1.0)
- **Facts** - Store and recall information across sessions with tags and confidence scores
- **Lessons** - Learn from successes and failures, track what works
- **Entities** - Track people, projects, tools, and their attributes over time
- **Semantic Search** - Full-text search powered by SQLite FTS5
- **Auto-cleanup** - Forget stale information automatically based on age and access patterns
- **Zero Dependencies** - Just Python 3.8+ and the built-in SQLite module

### Enhanced (v2.0)
- **Knowledge Graph** - Entity relationship mapping with temporal edges
- **Hybrid Recall** - Vector + keyword + graph fusion search
- **Reflection** - Synthesize insights from accumulated memories
- **Procedures** - Reusable workflow templates with step-by-step instructions
- **CJK Support** - Chinese/Japanese/Korean search via LIKE fallback
- **Fail-safe** - All v2.0 enhancements degrade gracefully to v1.0 on error

## Quick Start

```python
from agent_memory import AgentMemory

mem = AgentMemory()

# Remember facts
mem.remember("Alex prefers morning meetings", tags=["preference", "scheduling"])
mem.remember("Project deadline is March 15", tags=["project", "deadline"], confidence=1.0)

# Recall later
facts = mem.recall("meeting preference")
for f in facts:
    print(f.content, f.tags)

# Learn from experience
mem.learn(
    action="Sent report without proofreading",
    context="report_writing",
    outcome="negative",
    insight="Always proofread reports before sending"
)

# Track entities
mem.track_entity("Alex", "person", {"role": "manager", "team": "engineering"})
mem.track_entity("trading-bot", "project", {"language": "Python", "status": "active"})

# Check what you know
print(mem.stats())
# {'active_facts': 2, 'lessons': 1, 'entities': 2, ...}
```

## Installation

### Option 1: pip install

```bash
pip install .
pip install ".[vector]"   # with vector search support
pip install ".[all]"       # all optional dependencies
```

### Option 2: Git Clone

```bash
git clone https://github.com/DEEP-IOS/agent-memory.git
cd agent-memory
pip install -e .
```

### Option 3: Just copy the file

Copy `agent_memory/memory.py` into your project. It has zero external dependencies -- only Python's standard library is required.

## API Reference

### Facts

```python
# Store a fact with optional metadata
fact_id = mem.remember(content, tags=[], source="conversation", confidence=0.9, expires_in_days=None)

# Search for facts using full-text search
facts = mem.recall(query, limit=10, tags=None)

# Retrieve a specific fact by ID
fact = mem.get_fact(fact_id)

# Replace outdated information
new_id = mem.supersede(old_fact_id, new_content)

# Remove a specific fact
mem.forget(fact_id)

# Clean up old, rarely-accessed facts
count = mem.forget_stale(days=30, min_access_count=0)
```

### Lessons

```python
# Record a lesson from experience
lesson_id = mem.learn(action, context, outcome, insight)
# outcome: "positive", "negative", or "neutral"

# Retrieve lessons, optionally filtered
lessons = mem.get_lessons(context=None, outcome=None, limit=10)

# Mark a lesson as applied (increments usage counter)
mem.apply_lesson(lesson_id)
```

### Entities

```python
# Track or update an entity
entity_id = mem.track_entity(name, entity_type, attributes={})

# Retrieve an entity
entity = mem.get_entity(name, entity_type)

# Link a fact to an entity for graph context
mem.link_fact_to_entity(fact_id, entity_id)
```

### Enhanced (v2.0)

```python
# Synthesize insights from accumulated memories
summary = mem.reflect()

# Store a reusable workflow
mem.add_procedure(name, description, steps=[], trigger_context="")

# Retrieve procedures matching a context
procedures = mem.get_procedures(context="code modification")

# Get knowledge graph context for an entity
context = mem.get_graph_context("Alex")
# Returns: {'entity': ..., 'neighbors': [...], 'edges': [...]}

# Get a combined working memory snapshot for a task
working = mem.get_working_memory("deploy the trading bot")
# Returns relevant facts, lessons, entities, and procedures in one call
```

### Utilities

```python
# Get memory statistics
stats = mem.stats()
# {'active_facts': N, 'lessons': N, 'entities': N, 'reflections': N, 'procedures': N}

# Export everything as JSON
data = mem.export_json()
```

## Configuration

```python
# Default: creates 'agent_memory.db' in the current directory
mem = AgentMemory()

# Custom database path
mem = AgentMemory(db_path="/path/to/memory.db")

# In-memory database for testing (data lost on close)
mem = AgentMemory(db_path=":memory:")
```

AgentMemory automatically upgrades to `EnhancedAgentMemory` when the enhanced modules are available. If they are missing, it falls back to the core v1.0 feature set with no errors.

## CLI Tools

Six command-line tools are included in the `cli/` directory for managing memory outside of Python code:

| Tool | Description |
|------|-------------|
| `fact.py` | Add, recall, list, supersede, and forget facts |
| `learn.py` | Record lessons, list by context/outcome, mark as applied |
| `entity.py` | Track entities, query by type, update attributes |
| `reflect.py` | Trigger reflection and view synthesized insights |
| `procedure.py` | Create and manage reusable workflow procedures |
| `graph.py` | Explore the knowledge graph and entity relationships |

Example usage:

```bash
# Remember a fact
python cli/fact.py add "Boss prefers async communication" -t preference communication

# List negative lessons
python cli/learn.py list --outcome negative

# Track an entity
python cli/entity.py add "trading-bot" project --attr '{"status": "active"}'
```

## Architecture

```
agent_memory/
    __init__.py          # Package entry point, auto-detects v1/v2
    memory.py            # Core v1.0 - facts, lessons, entities, FTS5
    enhanced_memory.py   # v2.0 - reflection, procedures, working memory
    vector_engine.py     # Optional vector search backend
    lite_graph.py        # Lightweight knowledge graph
cli/                     # Command-line interface tools
tests/                   # Unit, integration, and stress tests
```

## Testing

```bash
# Run core tests
python tests/test_memory.py

# Run enhanced feature tests
python tests/test_enhanced.py

# Run stress tests and real-scenario simulation
python tests/test_stress.py
```

## Contributing

Contributions, issues, and feature requests are welcome!

1. Fork the repository
2. Create your feature branch (`git checkout -b feature/new-feature`)
3. Commit your changes (`git commit -m 'Add new feature'`)
4. Push to the branch (`git push origin feature/new-feature`)
5. Open a Pull Request

## Acknowledgments

The v1.0 core memory system (`memory.py`) was originally created by [Dennis Da Menace](https://github.com/Dennis-Da-Menace) and published under the MIT License. The v2.0 enhancements (knowledge graph, hybrid recall, reflection, procedures, vector search) were built on top of this foundation.

## Disclaimer

This project is provided as-is, with no guarantees of continued maintenance, updates, or support. Use at your own discretion.

## License

MIT License. See [LICENSE](LICENSE) for details.
