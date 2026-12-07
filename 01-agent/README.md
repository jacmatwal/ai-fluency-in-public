# 01 Agent

**Status:** First version built, not yet run against the live API

## Goal

Build a working vertical agent from scratch: the model call, tool use, and the agent loop written by hand, so every piece is understood.

## Vertical

**Fitness.** The agent is a strength and conditioning coach for one athlete. It reads a training log, does exact training math, and writes training plans.

It works on a synthetic athlete ("Sam"): 12 weeks of lifting, rowing intervals and Zone 2 runs, three VO2 max tests and weekly body measurements, all generated from a fixed seed by [`scripts/make_sample_data.py`](scripts/make_sample_data.py). Nobody's real data is in this repo. The log has things a good coach should notice: a bench press that stalls at 82.5 kg from week 5, a deload in week 7, and a sick week in week 9.

## The three tasks

These are what the agent is built and graded on. Each has an answer that can be checked.

| Task | Example | How it can be checked |
| --- | --- | --- |
| Progress check | "How has my squat moved over the last 8 weeks?" | Numbers must match the log and the Epley e1RM formula |
| Engine and body check | "How have my VO2 max and resting heart rate changed since September?" | Values must match the log; trend reading must be right |
| 4-week program | "Write me a 4-week strength block, 3 days a week." | The saved plan is checked in code against the rules below |

Plan rules (in [`coach/prompts.py`](coach/prompts.py), provisional until I sign off):

- 8 to 16 working sets per week for each major muscle group (quads, hamstrings, glutes, chest, back, shoulders)
- Week 1 loads at 70% to 85% of the latest estimated 1RM
- No more than a 10% load increase per exercise from one week to the next
- At least 120 s rest on the main lifts
- Only exercises the athlete has equipment for, only on days they're available

## Tools

| Tool | What it does |
| --- | --- |
| `get_profile` | Athlete profile, equipment, available days, injuries, and the exercise library |
| `get_workouts` | Logged sessions in a date range, optionally one exercise or session type |
| `get_body_metrics` | One metric over time: weight, body fat, waist, resting HR, VO2 max |
| `compute_training_stats` | Exact math: e1RM history (Epley), weekly sets per muscle and tonnage, heart-rate zones (Karvonen) |
| `save_plan` | Saves a plan as structured JSON so it can be graded |

## Run it

```bash
cd 01-agent
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

ant auth login            # or: export ANTHROPIC_API_KEY=...
python -m coach -v "How has my squat moved over the last 8 weeks?"
python -m coach -v "Write me a 4-week strength block, 3 days a week."
python -m coach -v --fail get_body_metrics "How has my VO2 max changed?"   # tool failure on purpose
```

From Python (this is what the evals call):

```python
from coach import run_agent
transcript = run_agent("How has my squat moved over the last 8 weeks?")
print(transcript["final_text"])
```

Tests use a fake API server, so they cost nothing: `pytest`.

## Every run is logged

Each run writes `transcripts/<run_id>.json` (git-ignored; copy good ones into `examples/` to publish them). A transcript holds the task, the model and effort, the git commit the code ran at, every message, every tool call with its input and result, the stop reason, the turn count, and token usage per turn with a rough cost. Plans go to `plans/`.

## How it works

[HOW-IT-WORKS.md](HOW-IT-WORKS.md) explains each part in plain language.

| File | Part |
| --- | --- |
| [`coach/loop.py`](coach/loop.py) | The agent loop and `run_agent` |
| [`coach/tools.py`](coach/tools.py) | Tool definitions, input checking, and tool code |
| [`coach/prompts.py`](coach/prompts.py) | System prompt and plan rules |
| [`coach/transcript.py`](coach/transcript.py) | Transcript format and logging |

## Finish line

The agent completes real fitness tasks end to end, and the code is here to read.
