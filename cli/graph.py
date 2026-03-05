#!/usr/bin/env python3
"""CLI wrapper for AgentMemory knowledge graph operations."""

import sys
import json
import argparse
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
from agent_memory import AgentMemory


def main():
    parser = argparse.ArgumentParser(description="Explore knowledge graph relationships")
    parser.add_argument("--db", help="Database path", default=None)
    subparsers = parser.add_subparsers(dest="command", required=True)

    # context command
    ctx_p = subparsers.add_parser("context", help="Get entity's graph neighborhood")
    ctx_p.add_argument("entity", help="Entity name to explore")
    ctx_p.add_argument("--depth", "-d", type=int, default=2,
                       help="Traversal depth (default: 2)")
    ctx_p.add_argument("--format", "-f", choices=["text", "json"], default="text")

    # stats command
    subparsers.add_parser("stats", help="Show knowledge graph statistics")

    args = parser.parse_args()
    mem = AgentMemory(db_path=args.db)

    if not hasattr(mem, 'get_graph_context'):
        print("❌ Enhanced memory not available. Graph features require EnhancedAgentMemory.")
        sys.exit(1)

    if args.command == "context":
        ctx = mem.get_graph_context(args.entity)

        if args.format == "json":
            print(json.dumps(ctx, indent=2, ensure_ascii=False, default=str))
        else:
            print(f"🔗 Graph Context: {ctx.get('entity', args.entity)}")
            print("=" * 50)

            neighbors = ctx.get('neighbors', [])
            if neighbors:
                print(f"\n📡 Neighbors ({len(neighbors)}):")
                for n in neighbors:
                    if isinstance(n, dict):
                        rel = n.get('relation', '→')
                        target = n.get('target', n.get('name', str(n)))
                        print(f"  {rel} {target}")
                    else:
                        print(f"  → {n}")
            else:
                print("\n  No neighbors found.")

            paths = ctx.get('paths', [])
            if paths:
                print(f"\n🛤️ Paths ({len(paths)}):")
                for p in paths:
                    print(f"  {p}")
            print()

    elif args.command == "stats":
        stats = mem.stats()
        print("🔗 Knowledge Graph Statistics")
        print("=" * 40)
        print(f"  Entities tracked: {stats.get('entities', 0)}")
        print(f"  Graph nodes: {stats.get('graph_nodes', 'N/A')}")
        print(f"  Graph edges: {stats.get('graph_edges', 'N/A')}")
        print(f"  Vector embeddings: {stats.get('vector_embeddings', 'N/A')}")
        print(f"  Reflections: {stats.get('reflections', 'N/A')}")
        print(f"  Procedures: {stats.get('procedures', 'N/A')}")

    mem.close()


if __name__ == "__main__":
    main()
