"""Command line entry point.

    python -m coach "How has my squat moved over the last 8 weeks?"
    python -m coach --effort high --fail get_workouts "How is my bench going?"
"""

import argparse

from .loop import run_agent


def main():
    p = argparse.ArgumentParser(prog="coach", description="Ask the fitness coach agent a question.")
    p.add_argument("task", help="What you want the coach to do, in plain English.")
    p.add_argument("--effort", default="medium", choices=["low", "medium", "high", "xhigh", "max"])
    p.add_argument("--max-turns", type=int, default=20)
    p.add_argument("--fail", action="append", default=None, metavar="TOOL", help="Make this tool return an error (repeatable).")
    p.add_argument("-v", "--verbose", action="store_true", help="Print each tool call.")
    args = p.parse_args()

    t = run_agent(args.task, effort=args.effort, max_turns=args.max_turns, fail_tools=args.fail)

    if args.verbose:
        for c in t["tool_calls"]:
            flag = " ERROR" if c["is_error"] else ""
            print(f"[turn {c['turn']}] {c['name']}({c['input']}){flag}")
        print()
    print(t["final_text"] or f"(no answer: {t['error']})")
    u = t["usage"]["total"]
    print(f"\n-- {t['turn_count']} turns, {len(t['tool_calls'])} tool calls, "
          f"{u['input_tokens'] + u['cache_read_input_tokens'] + u['cache_creation_input_tokens']} in / {u['output_tokens']} out tokens, "
          f"~${u['estimated_cost_usd']}. Transcript: {t.get('path')}")


if __name__ == "__main__":
    main()
