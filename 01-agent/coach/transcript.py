"""Turning a run into a JSON file you can read, diff and grade.

TRANSCRIPT_SCHEMA_VERSION bumps whenever the shape below changes, so the eval
code can refuse transcripts it does not understand.
"""

import json
import subprocess
from pathlib import Path

TRANSCRIPT_SCHEMA_VERSION = 1

# USD per million tokens for claude-opus-5-5, for a rough cost line in each
# transcript. Check current pricing before quoting these anywhere.
PRICES_PER_MTOK = {"input": 4.00, "output": 20.00, "cache_write": 5.00, "cache_read": 0.20}


def to_jsonable(content):
    """Message content is either a string or a list of blocks. SDK blocks are
    pydantic models; plain dicts (our tool results) pass through."""
    if isinstance(content, str):
        return content
    out = []
    for block in content:
        if hasattr(block, "model_dump"):
            out.append(block.model_dump(mode="json", exclude_none=True))
        else:
            out.append(block)
    return out


def usage_dict(usage):
    return {
        "input_tokens": usage.input_tokens or 0,
        "output_tokens": usage.output_tokens or 0,
        "cache_creation_input_tokens": getattr(usage, "cache_creation_input_tokens", None) or 0,
        "cache_read_input_tokens": getattr(usage, "cache_read_input_tokens", None) or 0,
    }


def total_usage(per_turn):
    keys = ["input_tokens", "output_tokens", "cache_creation_input_tokens", "cache_read_input_tokens"]
    total = {k: sum(t["usage"][k] for t in per_turn) for k in keys}
    p = PRICES_PER_MTOK
    total["estimated_cost_usd"] = round(
        (total["input_tokens"] * p["input"]
         + total["output_tokens"] * p["output"]
         + total["cache_creation_input_tokens"] * p["cache_write"]
         + total["cache_read_input_tokens"] * p["cache_read"]) / 1_000_000,
        4,
    )
    return total


def git_info(repo_dir):
    def git(*args):
        try:
            return subprocess.run(["git", *args], cwd=repo_dir, capture_output=True, text=True, timeout=5).stdout.strip()
        except (OSError, subprocess.SubprocessError):
            return ""
    sha = git("rev-parse", "HEAD") or None
    dirty = bool(git("status", "--porcelain", "--", ".")) if sha else None
    return {"commit_sha": sha, "dirty": dirty}


def write_transcript(transcript, transcripts_dir):
    transcripts_dir = Path(transcripts_dir)
    transcripts_dir.mkdir(parents=True, exist_ok=True)
    path = transcripts_dir / f"{transcript['run_id']}.json"
    path.write_text(json.dumps(transcript, indent=2) + "\n")
    return path
