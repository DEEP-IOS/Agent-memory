"""
End-to-end integration test: simulates real agent usage of enhanced memory.
"""
import sys
import os
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from agent_memory.memory import AgentMemory


def test_e2e():
    """Full agent workflow simulation"""
    with tempfile.NamedTemporaryFile(suffix='.db', delete=False) as f:
        db = f.name

    mem = AgentMemory(db)
    print(f"Type: {type(mem).__name__}")
    assert type(mem).__name__ == "EnhancedAgentMemory", "Auto-upgrade failed!"

    # 1. Store user preferences
    mem.remember("User prefers Chinese responses", tags=["preference", "language"], confidence=0.95)
    mem.remember("All data stored at /data/projects/", tags=["preference", "storage", "rule"], confidence=1.0)
    mem.remember("User timezone UTC+0", tags=["preference", "timezone"], confidence=0.9)

    # 2. Learn from experience
    mem.learn("Modified code without backup", "code_modification", "negative",
              "Always create backup before modifying code")
    mem.learn("Used hybrid search for memories", "memory_retrieval", "positive",
              "Vector + keyword + graph fusion works best")

    # 3. Track entities
    mem.track_entity("agent-alpha", "agent", {"model": "LLM-Alpha", "context": "262k", "port": "8001"})
    mem.track_entity("Alice", "person", {"role": "admin", "location": "UK"})

    # 4. Add procedure
    mem.add_procedure("code_review_flow", "Standard code modification procedure",
        ["Backup original", "Read existing code", "Plan changes", "Implement", "Test", "Verify"],
        "code modification")

    # 5. Retrieval tests
    print("\n=== Retrieval Tests ===")

    # Recall facts
    prefs = mem.recall("preference language")
    assert len(prefs) >= 1, "Preference recall failed"
    print(f"  Preferences: {len(prefs)} facts found")

    # Lessons
    bad = mem.get_lessons(outcome="negative")
    assert len(bad) >= 1, "Negative lesson query failed"
    print(f"  Negative lessons: {len(bad)} found")
    for l in bad:
        print(f"    - {l.insight}")

    # Entity
    agent = mem.get_entity("agent-alpha", "agent")
    assert agent is not None and agent.attributes["model"] == "LLM-Alpha"
    print(f"  agent-alpha model: {agent.attributes['model']}")

    # Procedures
    procs = mem.get_procedures(context="code modification")
    assert len(procs) >= 1 and procs[0]["name"] == "code_review_flow"
    print(f"  Code procedures: {len(procs)}, name={procs[0]['name']}")

    # Graph context
    ctx = mem.get_graph_context("agent-alpha")
    assert ctx is not None
    print(f"  Graph: {ctx['entity']}, {len(ctx.get('neighbors', []))} neighbors")

    # Reflection
    summary = mem.reflect()
    assert summary is not None
    print(f"  Reflection: generated")

    # Working memory
    working = mem.get_working_memory("code modification task")
    print(f"  Working memory: {len(working)} slots")

    # Stats
    s = mem.stats()
    assert s["active_facts"] == 3
    assert s["lessons"] == 2
    assert s["entities"] == 2
    print(f"\n  Stats: {s['active_facts']} facts, {s['lessons']} lessons, {s['entities']} entities")
    print(f"  reflections={s.get('reflections', 'N/A')}, procedures={s.get('procedures', 'N/A')}")

    # Export
    exp = mem.export_json()
    assert exp["version"] == "2.0-enhanced"
    assert "reflections" in exp
    assert "procedures" in exp
    print(f"  Export version: {exp['version']}")

    mem.close()
    print("\nPASS")


if __name__ == "__main__":
    print("=== END-TO-END INTEGRATION TEST ===\n")
    test_e2e()
    print("\n" + "=" * 50)
    print("E2E INTEGRATION VERIFIED")
