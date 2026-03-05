#!/usr/bin/env python3
"""CLI wrapper for AgentMemory reflection operations."""

import sys
import json
import argparse
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
from agent_memory import AgentMemory


def main():
    parser = argparse.ArgumentParser(description="Generate memory reflections and insights")
    parser.add_argument("--db", help="Database path", default=None)
    parser.add_argument("--format", "-f", choices=["text", "json"], default="text",
                        help="Output format")

    args = parser.parse_args()
    mem = AgentMemory(db_path=args.db)

    # Check if enhanced features are available
    if not hasattr(mem, 'reflect'):
        print("❌ Enhanced memory not available. Reflection requires EnhancedAgentMemory.")
        sys.exit(1)

    # Generate reflection
    summary = mem.reflect()

    if summary is None:
        print("ℹ️ No memories to reflect on yet. Add some facts and lessons first.")
        sys.exit(0)

    if args.format == "json":
        output = {
            "reflection": summary,
            "stats": mem.stats()
        }
        print(json.dumps(output, indent=2, ensure_ascii=False))
    else:
        print("🧠 Memory Reflection")
        print("=" * 50)
        print(summary)
        print()
        stats = mem.stats()
        print(f"📊 Based on: {stats['active_facts']} facts, {stats['lessons']} lessons, "
              f"{stats['entities']} entities")

    mem.close()


if __name__ == "__main__":
    main()
