#!/usr/bin/env python3
"""CLI wrapper for AgentMemory procedure operations."""

import sys
import json
import argparse
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
from agent_memory import AgentMemory


def main():
    parser = argparse.ArgumentParser(description="Manage procedural memory (workflow templates)")
    parser.add_argument("--db", help="Database path", default=None)
    subparsers = parser.add_subparsers(dest="command", required=True)

    # add command
    add_p = subparsers.add_parser("add", help="Add a procedure")
    add_p.add_argument("name", help="Procedure name (e.g. code_review_flow)")
    add_p.add_argument("description", help="What this procedure does")
    add_p.add_argument("--steps", "-s", nargs="+", required=True,
                       help="Ordered steps of the procedure")
    add_p.add_argument("--trigger", "-t", default="",
                       help="Context that triggers this procedure")

    # list command
    list_p = subparsers.add_parser("list", help="List procedures")
    list_p.add_argument("--context", "-c", help="Filter by trigger context")
    list_p.add_argument("--format", "-f", choices=["text", "json"], default="text")

    args = parser.parse_args()
    mem = AgentMemory(db_path=args.db)

    if not hasattr(mem, 'add_procedure'):
        print("❌ Enhanced memory not available. Procedures require EnhancedAgentMemory.")
        sys.exit(1)

    if args.command == "add":
        proc_id = mem.add_procedure(
            name=args.name,
            description=args.description,
            steps=args.steps,
            trigger_context=args.trigger
        )
        print(f"✅ Procedure added [{proc_id}]: {args.name}")
        print(f"   Steps: {len(args.steps)}")
        for i, step in enumerate(args.steps, 1):
            print(f"   {i}. {step}")
        if args.trigger:
            print(f"   Trigger: {args.trigger}")

    elif args.command == "list":
        procs = mem.get_procedures(context=args.context)

        if not procs:
            context_msg = f" for context '{args.context}'" if args.context else ""
            print(f"No procedures found{context_msg}.")
            mem.close()
            return

        if hasattr(args, 'format') and args.format == "json":
            print(json.dumps(procs, indent=2, ensure_ascii=False))
        else:
            for p in procs:
                print(f"📋 {p['name']} [{p.get('id', 'N/A')}]")
                print(f"   {p['description']}")
                if p.get('trigger_context'):
                    print(f"   Trigger: {p['trigger_context']}")
                print(f"   Steps:")
                for i, step in enumerate(p['steps'], 1):
                    print(f"     {i}. {step}")
                stats_parts = []
                if p.get('success_count', 0) > 0:
                    stats_parts.append(f"✅ {p['success_count']}x success")
                if p.get('fail_count', 0) > 0:
                    stats_parts.append(f"❌ {p['fail_count']}x fail")
                if stats_parts:
                    print(f"   Stats: {', '.join(stats_parts)}")
                print()

    mem.close()


if __name__ == "__main__":
    main()
