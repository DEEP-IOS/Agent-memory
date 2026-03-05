# AgentMemory

[English](README.md)

**AI 智能体持久化记忆系统**

[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)
[![Python 3.8+](https://img.shields.io/badge/python-3.8+-blue.svg)](https://www.python.org/downloads/)

每次 AI 对话都从零开始。上次的上下文丢了，经验教训忘了，用户不得不反复重复自己说过的话。AgentMemory 提供一个轻量级、零依赖的持久化记忆层，让任何智能体都能跨会话记忆、学习和进化。

## 特性

### 核心功能 (v1.0)
- **事实记忆** - 跨会话存储和检索信息，支持标签和置信度评分
- **经验教训** - 从成功和失败中学习，追踪什么方法有效
- **实体追踪** - 记录人物、项目、工具及其属性变化
- **语义搜索** - 基于 SQLite FTS5 的全文检索
- **自动清理** - 根据时间和访问频率自动遗忘过期信息
- **零依赖** - 仅需 Python 3.8+ 和内置的 SQLite 模块

### 增强功能 (v2.0)
- **知识图谱** - 实体关系映射，支持时序边
- **混合检索** - 向量 + 关键词 + 图谱三路融合搜索
- **反思总结** - 从累积记忆中提炼洞察
- **流程模板** - 可复用的工作流程，含分步指引
- **中日韩支持** - 通过 LIKE 回退实现 CJK 全文搜索
- **故障安全** - 所有 v2.0 增强功能出错时自动降级为 v1.0

## 快速开始

```python
from agent_memory import AgentMemory

mem = AgentMemory()

# 记忆事实
mem.remember("小明习惯早上开会", tags=["偏好", "日程"])
mem.remember("项目截止日期是3月15日", tags=["项目", "截止日期"], confidence=1.0)

# 之后检索
facts = mem.recall("开会偏好")
for f in facts:
    print(f.content, f.tags)

# 从经验中学习
mem.learn(
    action="没有校对就发送了报告",
    context="报告撰写",
    outcome="negative",
    insight="发送报告前务必校对"
)

# 追踪实体
mem.track_entity("小明", "person", {"role": "经理", "team": "工程部"})
mem.track_entity("trading-bot", "project", {"language": "Python", "status": "进行中"})

# 查看记忆统计
print(mem.stats())
# {'active_facts': 2, 'lessons': 1, 'entities': 2, ...}
```

## 安装

### 方式一：pip 安装

```bash
pip install .
pip install ".[vector]"   # 包含向量搜索支持
pip install ".[all]"       # 安装所有可选依赖
```

### 方式二：Git 克隆

```bash
git clone https://github.com/DEEP-IOS/agent-memory.git
cd agent-memory
pip install -e .
```

### 方式三：直接复制文件

将 `agent_memory/memory.py` 复制到你的项目中即可。零外部依赖，只用到 Python 标准库。

## API 参考

### 事实管理

```python
# 存储事实，可附加元数据
fact_id = mem.remember(content, tags=[], source="conversation", confidence=0.9, expires_in_days=None)

# 全文搜索事实
facts = mem.recall(query, limit=10, tags=None)

# 按 ID 获取特定事实
fact = mem.get_fact(fact_id)

# 用新信息替代旧信息
new_id = mem.supersede(old_fact_id, new_content)

# 删除指定事实
mem.forget(fact_id)

# 清理长期未访问的旧事实
count = mem.forget_stale(days=30, min_access_count=0)
```

### 经验教训

```python
# 记录一条经验教训
lesson_id = mem.learn(action, context, outcome, insight)
# outcome 取值: "positive"（成功）, "negative"（失败）, "neutral"（中性）

# 检索教训，支持按上下文和结果筛选
lessons = mem.get_lessons(context=None, outcome=None, limit=10)

# 标记教训已被应用（递增使用计数）
mem.apply_lesson(lesson_id)
```

### 实体管理

```python
# 追踪或更新实体
entity_id = mem.track_entity(name, entity_type, attributes={})

# 获取实体信息
entity = mem.get_entity(name, entity_type)

# 将事实关联到实体，建立图谱上下文
mem.link_fact_to_entity(fact_id, entity_id)
```

### 增强功能 (v2.0)

```python
# 从累积记忆中反思总结
summary = mem.reflect()

# 存储可复用的工作流程
mem.add_procedure(name, description, steps=[], trigger_context="")

# 按上下文检索流程
procedures = mem.get_procedures(context="代码修改")

# 获取实体的知识图谱上下文
context = mem.get_graph_context("小明")
# 返回: {'entity': ..., 'neighbors': [...], 'edges': [...]}

# 获取任务相关的综合工作记忆快照
working = mem.get_working_memory("部署交易机器人")
# 一次调用返回相关的事实、教训、实体和流程
```

### 工具方法

```python
# 获取记忆统计信息
stats = mem.stats()
# {'active_facts': N, 'lessons': N, 'entities': N, 'reflections': N, 'procedures': N}

# 导出全部数据为 JSON
data = mem.export_json()
```

## 配置说明

```python
# 默认：在当前目录创建 agent_memory.db
mem = AgentMemory()

# 自定义数据库路径
mem = AgentMemory(db_path="/path/to/memory.db")

# 内存数据库，适用于测试（关闭后数据丢失）
mem = AgentMemory(db_path=":memory:")
```

当增强模块可用时，AgentMemory 会自动升级为 `EnhancedAgentMemory`。如果增强模块缺失，则回退到 v1.0 核心功能，不会报错。

## CLI 工具

`cli/` 目录下包含六个命令行工具，方便在 Python 代码之外管理记忆：

| 工具 | 功能说明 |
|------|----------|
| `fact.py` | 添加、检索、列出、替代和遗忘事实 |
| `learn.py` | 记录教训，按上下文/结果筛选，标记已应用 |
| `entity.py` | 追踪实体，按类型查询，更新属性 |
| `reflect.py` | 触发反思总结，查看提炼的洞察 |
| `procedure.py` | 创建和管理可复用的工作流程 |
| `graph.py` | 浏览知识图谱和实体关系 |

使用示例：

```bash
# 记忆一个事实
python cli/fact.py add "老板偏好异步沟通" -t 偏好 沟通

# 列出失败的教训
python cli/learn.py list --outcome negative

# 追踪一个实体
python cli/entity.py add "trading-bot" project --attr '{"status": "进行中"}'
```

## 项目结构

```
agent_memory/
    __init__.py          # 包入口，自动检测 v1/v2
    memory.py            # v1.0 核心 - 事实、教训、实体、FTS5
    enhanced_memory.py   # v2.0 增强 - 反思、流程、工作记忆
    vector_engine.py     # 可选的向量搜索引擎
    lite_graph.py        # 轻量级知识图谱
cli/                     # 命令行工具
tests/                   # 单元测试、集成测试、压力测试
```

## 运行测试

```bash
# 运行核心测试
python tests/test_memory.py

# 运行增强功能测试
python tests/test_enhanced.py

# 运行压力测试和真实场景模拟
python tests/test_stress.py
```

## 参与贡献

欢迎提交贡献、问题反馈和功能建议！

1. Fork 本仓库
2. 创建功能分支 (`git checkout -b feature/new-feature`)
3. 提交更改 (`git commit -m '添加新功能'`)
4. 推送分支 (`git push origin feature/new-feature`)
5. 发起 Pull Request

## 致谢

v1.0 核心记忆系统 (`memory.py`) 由 [Dennis Da Menace](https://github.com/Dennis-Da-Menace) 创建并以 MIT 许可证发布。v2.0 增强功能（知识图谱、混合检索、反思系统、流程模板、向量搜索）在此基础上构建。

## 免责声明

本项目按原样提供，不保证持续维护、更新或技术支持。使用者需自行承担使用风险。

## 许可证

MIT 许可证。详见 [LICENSE](LICENSE)。
