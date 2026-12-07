# How the coach agent works

This is the plain-language version. Every part below points at the code that does it.

## 1. A model call is just a function call over HTTP

You send the API a list of messages and get one message back. That's it. The model has no memory between calls: every call, you send the whole conversation again. So "a conversation" is just a Python list you keep appending to.

In [`loop.py`](coach/loop.py) that list is `messages`. It starts with one entry, the user's question.

## 2. Tools are a menu, not code the model runs

Along with the messages, you send a list of tool definitions ([`tools.py`](coach/tools.py), `TOOL_DEFINITIONS`). Each has a name, a description in plain English, and a JSON Schema describing its input.

The model can't run anything. When it wants data, it replies with a `tool_use` block that says, in effect, "please call `compute_training_stats` with `{"stat": "e1rm_history", "exercise": "Back Squat"}`." The reply's `stop_reason` is `"tool_use"`, meaning "I paused because I need you to do something."

Our code then runs the real Python function and sends the result back as a `tool_result` block in a new user message. The model reads it and carries on.

The tool description matters a lot: it is the only thing the model knows about the tool. That's why `compute_training_stats` spells out its formulas. A vague description gets vague tool use.

## 3. The loop

The agent is this, in [`loop.py`](coach/loop.py):

```
messages = [user question]
repeat up to max_turns:
    reply = model(messages, tools)
    add reply to messages
    if reply is a final answer: stop
    for each tool the model asked for:
        run it
    add all the results to messages as one user message
```

That's the whole "agent". Frameworks wrap this loop and hide it. Writing it out shows there's nothing magic: the model decides what to do next, and the loop just carries out its requests and reports back.

Some details that matter more than they look:

- **Append, never edit.** The reply goes into `messages` exactly as it came back, including the model's thinking blocks. Editing history breaks the model's reasoning chain and makes caching useless.
- **All tool results go back in one message.** The model can ask for several tools at once (it often grabs the profile and the stats together). Sending the results back together keeps it doing that.
- **A turn limit.** `max_turns` stops a model stuck in a loop from running up a bill.
- **Every way to stop is handled.** A finished answer (`end_turn`), a refusal, running out of output space (`max_tokens`), an API error, or hitting the turn limit. Each one is recorded instead of crashing.

## 4. Tool errors are information, not crashes

If the model sends bad input (a made-up exercise name, a date like "Sept 1"), the tool returns an error message with `is_error: true` instead of throwing. Good error messages help the model fix itself: asking for "Squat" returns "Unknown exercise 'Squat'. Did you mean ['Back Squat', 'Front Squat']?", and the next call is usually right.

`validate()` in [`tools.py`](coach/tools.py) checks input against the schema before any tool runs. The API normally sends well-formed input, but "normally" isn't a guarantee.

`fail_tools` lets you make a tool fail on purpose. The evals use it to check the coach says "I couldn't get your VO2 max data" instead of inventing a number.

## 5. Let code do the math

Language models are bad at arithmetic and great at deciding which arithmetic to do. So the model never computes an estimated 1RM itself. It calls `compute_training_stats`, which applies the Epley formula, `weight × (1 + reps / 30)`, exactly. This also makes the agent gradable: an eval can compute the same number and compare.

## 6. The system prompt is the job description

[`prompts.py`](coach/prompts.py) tells the model who it is, what today's date is, and how to behave: base claims on fetched data, admit tool failures, keep answers short. The plan rules are hard numbers (8 to 16 sets per muscle per week, 10% max weekly load jump), because "program sensibly" can't be checked and "8 to 16 sets" can.

Today's date is pinned to 2026-11-30 rather than the real date, so a question like "the last 8 weeks" means the same thing every run. Evals need runs to be repeatable.

## 7. Transcripts are the raw material for everything next

Every run writes a JSON file ([`transcript.py`](coach/transcript.py)) with the full conversation, every tool call and result, token usage, the model, and the git commit of the code. That last one means any result can be traced back to exactly the code that produced it.

Transcripts are what you read to understand why the agent did something, what the evals grade, and later, raw material for fine-tuning an open model.

## 8. Settings worth knowing

- **Model:** `claude-opus-5-5`.
- **Thinking:** adaptive, meaning the model decides how much to think before each step. `display: "summarized"` puts a readable summary of that thinking into the transcript.
- **Effort:** `medium` by default. Higher effort means more thinking and more tokens. Try `--effort high` on the plan task and compare transcripts.
- **Prompt caching:** turned on. Each turn resends the whole conversation, and caching makes the repeated part much cheaper. Check `cache_read_input_tokens` in a transcript to see it working.
- **Refusal fallback:** if a safety filter wrongly declines, the API retries on a fallback model in the same call. Unlikely to matter for fitness, but it means a false alarm doesn't kill a run.
