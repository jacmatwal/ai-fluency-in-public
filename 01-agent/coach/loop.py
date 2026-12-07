"""The agent loop, written by hand.

The whole idea of an "agent" fits in one while loop:

    1. Send the conversation so far (plus the tool list) to the model.
    2. If the model asked to use tools, run them, append the results to the
       conversation, and go back to step 1.
    3. If the model gave a final answer instead, stop.

Everything else in this file is bookkeeping: recording what happened so the
run can be read and graded later, and stopping safely when something goes wrong.
"""

import os
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

import anthropic

from .prompts import build_system_prompt
from .tools import TOOL_DEFINITIONS, load_data, run_tool
from .transcript import TRANSCRIPT_SCHEMA_VERSION, git_info, to_jsonable, total_usage, usage_dict, write_transcript

AGENT_DIR = Path(__file__).resolve().parent.parent
DEFAULT_MODEL = "claude-opus-5-5"
DEFAULT_TODAY = "2026-11-30"  # pinned so runs are reproducible; the sample log ends 2026-11-29
MAX_TOKENS = 16000


def run_agent(
    task: str,
    *,
    model: str = DEFAULT_MODEL,
    effort: str = "medium",
    max_turns: int = 20,
    today: str = DEFAULT_TODAY,
    fail_tools=None,
    transcripts_dir=AGENT_DIR / "transcripts",
    plans_dir=AGENT_DIR / "plans",
    data_file=None,
    client=None,
    save: bool = True,
) -> dict:
    """Run the coach on one task and return the full transcript as a dict.

    fail_tools: tool names that should return an error instead of running
        (also read from the COACH_FAIL_TOOLS env var, comma-separated). For evals.
    client: pass a fake client in tests; by default a real Anthropic client.
    """
    if fail_tools is None:
        fail_tools = [t for t in os.environ.get("COACH_FAIL_TOOLS", "").split(",") if t]
    client = client or anthropic.Anthropic()
    data = load_data(data_file) if data_file else load_data()
    system = build_system_prompt(today, data["log_start"], data["log_end"])

    run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ") + "-" + uuid.uuid4().hex[:6]
    ctx = {"run_id": run_id, "plans_dir": plans_dir, "saved_plans": []}
    started = time.time()

    # The conversation. It only ever grows: we append, never edit. That keeps
    # prompt caching effective and keeps the model's earlier reasoning valid.
    messages = [{"role": "user", "content": task}]
    turns, tool_calls = [], []
    stop_reason, final_text, error = None, "", None

    for turn in range(1, max_turns + 1):
        # --- Step 1: ask the model what to do next ---------------------------
        t0 = time.time()
        try:
            response = client.beta.messages.create(
                model=model,
                max_tokens=MAX_TOKENS,
                system=system,
                tools=TOOL_DEFINITIONS,
                messages=messages,
                thinking={"type": "adaptive", "display": "summarized"},
                output_config={"effort": effort},
                cache_control={"type": "ephemeral"},
                # If a safety classifier declines, retry on a fallback model
                # inside the same call instead of failing the run.
                betas=["server-side-fallback-2026-07-01"],
                fallbacks="default",
            )
        except anthropic.APIError as e:
            stop_reason, error = "api_error", f"{type(e).__name__}: {e}"
            break

        stop_reason = response.stop_reason
        turns.append({
            "turn": turn,
            "stop_reason": stop_reason,
            "model": response.model,
            "latency_ms": round((time.time() - t0) * 1000),
            "usage": usage_dict(response.usage),
        })
        # Append the model's reply exactly as it came back, thinking blocks
        # included. Editing or dropping them breaks the next request.
        messages.append({"role": "assistant", "content": response.content})

        # --- Step 3: no tool calls means the model is done --------------------
        if stop_reason == "end_turn":
            final_text = "".join(b.text for b in response.content if b.type == "text")
            break
        if stop_reason == "refusal":
            details = getattr(response, "stop_details", None)
            error = f"refused: {details.category if details else 'unknown'}"
            break
        if stop_reason == "max_tokens":
            error = "hit max_tokens before finishing"
            break
        if stop_reason == "pause_turn":  # only with server tools; resend as-is to continue
            continue

        # --- Step 2: run every tool the model asked for -----------------------
        results = []
        for block in response.content:
            if block.type != "tool_use":
                continue
            t1 = time.time()
            text, is_error = run_tool(block.name, block.input, data, ctx, fail_tools)
            tool_calls.append({
                "turn": turn, "id": block.id, "name": block.name, "input": block.input,
                "result": text, "is_error": is_error, "duration_ms": round((time.time() - t1) * 1000),
            })
            results.append({"type": "tool_result", "tool_use_id": block.id, "content": text, "is_error": is_error})
        # All results go back together in one user message.
        messages.append({"role": "user", "content": results})
    else:
        stop_reason, error = "max_turns", f"stopped after {max_turns} turns without a final answer"

    transcript = {
        "schema_version": TRANSCRIPT_SCHEMA_VERSION,
        "run_id": run_id,
        "task": task,
        "model": model,
        "effort": effort,
        "today": today,
        "fail_tools": list(fail_tools),
        "git": git_info(AGENT_DIR),
        "started_at": datetime.fromtimestamp(started, timezone.utc).isoformat(),
        "duration_s": round(time.time() - started, 2),
        "stop_reason": stop_reason,
        "error": error,
        "turn_count": len(turns),
        "final_text": final_text,
        "tool_calls": tool_calls,
        "saved_plans": ctx["saved_plans"],
        "usage": {"per_turn": turns, "total": total_usage(turns)},
        "system": system,
        "tools": TOOL_DEFINITIONS,
        "messages": [{"role": m["role"], "content": to_jsonable(m["content"])} for m in messages],
    }
    if save:
        transcript["path"] = str(write_transcript(transcript, transcripts_dir))
    return transcript
