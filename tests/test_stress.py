"""
Round 3: Comprehensive stress test + real scenario simulation
"""
import sys
import os
import tempfile
import sqlite3
import time
import json

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from agent_memory.memory import AgentMemory, Fact, Lesson, Entity


def test_stress():
    """TEST A: 100 facts + 50 lessons + 20 entities"""
    with tempfile.NamedTemporaryFile(suffix='.db', delete=False) as f:
        db = f.name

    mem = AgentMemory(db)

    t0 = time.time()
    fact_ids = []
    for i in range(100):
        fid = mem.remember(
            f'Stress test fact number {i} about topic {i % 10}',
            tags=[f'topic{i%10}', 'stress']
        )
        fact_ids.append(fid)

    for i in range(50):
        mem.learn(f'Action {i}', f'context_{i%5}',
                  ['positive', 'negative', 'neutral'][i%3], f'Insight {i}')

    for i in range(20):
        mem.track_entity(
            f'Entity{i}',
            ['person', 'project', 'tool', 'company'][i%4],
            {'index': i, 'group': f'G{i%3}'}
        )
    t1 = time.time()

    # Verify counts
    s = mem.stats()
    assert s['active_facts'] == 100, f"Expected 100, got {s['active_facts']}"
    assert s['lessons'] == 50
    assert s['entities'] == 20
    print(f"  Insert 170 records: {t1-t0:.2f}s")
    print(f"  Stats: {s['active_facts']} facts, {s['lessons']} lessons, {s['entities']} entities")

    # Recall performance
    t2 = time.time()
    for i in range(20):
        results = mem.recall(f'topic {i % 10}')
    t3 = time.time()
    print(f"  20 recalls: {t3-t2:.2f}s (avg {(t3-t2)/20*1000:.1f}ms)")

    # Filtered recall
    results_filtered = mem.recall('topic', tags=['topic3'])
    assert all('topic3' in f.tags for f in results_filtered)
    print(f"  Filtered recall: {len(results_filtered)} results for tag=topic3")

    # Forget stale
    deleted = mem.forget_stale(days=0, min_access_count=999)
    print(f"  forget_stale: deleted={deleted}")

    # Export
    t4 = time.time()
    export = mem.export_json()
    t5 = time.time()
    assert len(export['lessons']) == 50
    assert len(export['entities']) == 20
    print(f"  Export: {t5-t4:.2f}s, {len(json.dumps(export))} bytes")

    mem.close()
    print("  PASS")


def test_real_scenario():
    """TEST B: Real agent daily workflow"""
    with tempfile.NamedTemporaryFile(suffix='.db', delete=False) as f:
        db = f.name

    mem = AgentMemory(db)

    # 1. User preferences
    mem.remember('User prefers Chinese responses', tags=['preference', 'language'],
                 source='conversation', confidence=0.95)
    mem.remember('All data stored at /data/projects/', tags=['preference', 'storage', 'rule'],
                 confidence=1.0)
    mem.remember('system drive only for system configs', tags=['rule', 'constraint', 'storage'],
                 confidence=1.0)
    mem.remember('User timezone UTC+0, located in UK', tags=['preference', 'timezone'],
                 confidence=0.9)

    # 2. Agent lessons
    mem.learn('Modified code without backup', 'code_modification', 'negative',
              'Always create backup before modifying code')
    mem.learn('Used hybrid search for memories', 'memory_retrieval', 'positive',
              'Vector + keyword + graph fusion works best')
    mem.learn('Handled too many tasks at once', 'task_management', 'negative',
              'Break complex tasks into steps, verify each before continuing')

    # 3. Entity tracking
    mem.track_entity('User', 'person', {'role': 'user', 'location': 'UK', 'timezone': 'UTC+0'})
    mem.track_entity('MyProject', 'project', {'type': 'AI Agent Framework'})
    mem.track_entity('agent-alpha', 'agent', {'model': 'LLM-Alpha', 'context': '262k', 'port': '8001'})
    mem.track_entity('agent-beta', 'agent', {'model': 'LLM-Beta', 'port': '8002'})

    # 4. Procedure memory
    mem.add_procedure(
        name='code_review_flow',
        description='Standard code modification procedure',
        steps=['Backup original file', 'Read and understand existing code',
               'Design modification plan', 'Implement changes',
               'Run tests', 'Verify compatibility'],
        trigger_context='code modification'
    )

    # 5. Retrieval tests
    print("  Queries:")

    # User preference
    prefs = mem.recall('preference language')
    assert len(prefs) >= 1
    print(f"    preference query => {len(prefs)} results")

    # Storage rules
    rules = mem.recall('storage', tags=['rule'])
    assert len(rules) >= 1
    print(f"    storage [rule] => {len(rules)} results")

    # Negative lessons
    bad = mem.get_lessons(outcome='negative')
    assert len(bad) >= 2
    print(f"    negative lessons => {len(bad)} found")

    # Entity
    agent = mem.get_entity('agent-alpha', 'agent')
    assert agent is not None and agent.attributes['model'] == 'LLM-Alpha'
    print(f"    agent-alpha => model={agent.attributes['model']}")

    # Procedures
    procs = mem.get_procedures(context='code modification')
    assert len(procs) >= 1 and procs[0]['name'] == 'code_review_flow'
    print(f"    procedure => {procs[0]['name']} ({len(procs[0]['steps'])} steps)")

    # Graph context
    ctx = mem.get_graph_context('User')
    print(f"    graph context => {ctx['entity']}, {len(ctx['neighbors'])} neighbors")

    # Reflect
    summary = mem.reflect()
    assert summary is not None
    print(f"    reflect => generated")

    # Working memory
    working = mem.get_working_memory('user preferences and rules')
    print(f"    working memory => {len(working)} slots")

    # Final stats
    s = mem.stats()
    print(f"  Final stats: {s['active_facts']} facts, {s['lessons']} lessons, {s['entities']} entities")
    assert s['active_facts'] == 4
    assert s['lessons'] == 3
    assert s['entities'] == 4

    # Export format
    exp = mem.export_json()
    assert exp['version'] == '2.0-enhanced'
    assert 'reflections' in exp and 'procedures' in exp
    print(f"  Export version: {exp['version']}")

    mem.close()
    print("  PASS")


def test_original_regression():
    """TEST C: Original test_memory.py full regression"""

    def run_test(name, fn):
        with tempfile.NamedTemporaryFile(suffix='.db', delete=False) as f:
            db_path = f.name
        try:
            fn(db_path)
            print(f"  {name}: PASS")
        except Exception as e:
            print(f"  {name}: FAIL - {e}")
            raise

    def test_basic_facts(db):
        mem = AgentMemory(db)
        fid = mem.remember("Test fact", tags=["test"])
        assert fid is not None
        facts = mem.recall("Test fact")
        assert len(facts) >= 1
        assert facts[0].content == "Test fact"
        assert "test" in facts[0].tags
        fact = mem.get_fact(fid)
        assert fact is not None and fact.id == fid
        mem.forget(fid)
        assert mem.get_fact(fid) is None
        # After forget, remember should still work (FTS bug fix)
        fid2 = mem.remember("After forget fact")
        assert fid2 is not None
        mem.close()

    def test_lessons(db):
        mem = AgentMemory(db)
        lid = mem.learn("Test action", "testing", "positive", "Tests are good")
        assert lid is not None
        lessons = mem.get_lessons(context="testing")
        assert len(lessons) >= 1
        assert lessons[0].action == "Test action"
        assert lessons[0].outcome == "positive"
        assert len(mem.get_lessons(outcome="positive")) >= 1
        assert len(mem.get_lessons(outcome="negative")) == 0
        mem.close()

    def test_entities(db):
        mem = AgentMemory(db)
        eid = mem.track_entity("TestPerson", "person", {"role": "tester"})
        assert eid is not None
        entity = mem.get_entity("TestPerson", "person")
        assert entity is not None
        assert entity.name == "TestPerson"
        assert entity.attributes["role"] == "tester"
        mem.track_entity("TestPerson", "person", {"role": "senior tester"})
        entity2 = mem.get_entity("TestPerson", "person")
        assert entity2.attributes["role"] == "senior tester"
        mem.close()

    def test_supersede(db):
        mem = AgentMemory(db)
        old_id = mem.remember("Old fact")
        new_id = mem.supersede(old_id, "New fact")
        old_fact = mem.get_fact(old_id)
        assert old_fact.superseded_by == new_id
        facts = mem.recall("fact")
        contents = [f.content for f in facts]
        assert "New fact" in contents
        mem.close()

    def test_stats(db):
        mem = AgentMemory(db)
        mem.remember("Fact 1")
        mem.remember("Fact 2")
        mem.learn("Action", "context", "positive", "insight")
        mem.track_entity("Entity", "type", {})
        stats = mem.stats()
        assert stats["active_facts"] == 2
        assert stats["lessons"] == 1
        assert stats["entities"] == 1
        mem.close()

    def test_export(db):
        mem = AgentMemory(db)
        mem.remember("Export test fact", tags=["export"])
        mem.learn("Export action", "export", "neutral", "Export insight")
        mem.track_entity("ExportEntity", "test", {"key": "value"})
        data = mem.export_json()
        assert "exported_at" in data
        assert len(data["facts"]) >= 1
        assert len(data["lessons"]) >= 1
        assert len(data["entities"]) >= 1
        mem.close()

    run_test("basic_facts", test_basic_facts)
    run_test("lessons", test_lessons)
    run_test("entities", test_entities)
    run_test("supersede", test_supersede)
    run_test("stats", test_stats)
    run_test("export", test_export)


if __name__ == "__main__":
    print("=== ROUND 3: STRESS TEST + REAL SCENARIO ===\n")

    print("[TEST A] Stress: 100 facts + 50 lessons + 20 entities")
    test_stress()

    print()
    print("[TEST B] Real scenario: Agent daily workflow")
    test_real_scenario()

    print()
    print("[TEST C] Original test_memory.py full regression")
    test_original_regression()

    print()
    print("=" * 50)
    print("ALL ROUND 3 TESTS PASSED")
    print("  A: Stress (170 records) - PASS")
    print("  B: Real scenario (Agent workflow) - PASS")
    print("  C: Original regression (6 tests) - PASS")
    print()
    print("TOTAL: 3 rounds, 22+ tests, 0 failures")
