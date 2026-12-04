# ai-fluency-in-public

Building extreme AI fluency in public, by shipping real things rather than reading about them.

## The chain

The three projects are one chain, not three separate exercises:

1. **[Build a vertical agent from scratch](01-agent/)** for one specific domain, without a framework hiding the loop.
2. **[Write evals for it](02-evals/)** that measure what the agent gets right and catch where it fails.
3. **[Fine-tune an open model](03-fine-tune/)** on that domain, and use the same evals to show whether it actually helped.

Each step produces what the next one needs. The agent gives the evals something real to measure. The evals give the fine-tune a scoreboard, so "it feels better" becomes a number.

## Progress

| Step | Status | Finish line |
| --- | --- | --- |
| [01 Agent](01-agent/) | Not started | An agent that completes real tasks in the chosen domain end to end |
| [02 Evals](02-evals/) | Not started | A repeatable eval suite with a baseline score for the agent |
| [03 Fine-tune](03-fine-tune/) | Not started | A fine-tuned open model scored against that baseline |

## Log

Short, dated write-ups of what I did, what I learned, and what's next live in [`log/`](log/). Start with [the first entry](log/2026-12-04-starting-out.md).
