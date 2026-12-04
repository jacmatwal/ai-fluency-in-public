"""Loop tests with a fake API server.

We use the real Anthropic SDK but point it at an in-process fake (httpx
MockTransport), so the request the SDK builds is real and we can inspect it,
without spending tokens.
"""

import json

import anthropic
import httpx2 as httpx

from coach import run_agent


def message(content, stop_reason, n=1):
    return {
        "id": f"msg_{n}", "type": "message", "role": "assistant", "model": "claude-opus-5-5",
        "content": content, "stop_reason": stop_reason, "stop_sequence": None,
        "usage": {"input_tokens": 100, "output_tokens": 20, "cache_read_input_tokens": 50, "cache_creation_input_tokens": 0},
    }


def fake_client(responses):
    requests = []

    def handler(request):
        requests.append(json.loads(request.content))
        return httpx.Response(200, json=responses[len(requests) - 1])

    client = anthropic.Anthropic(api_key="test", base_url="http://fake", http_client=httpx.Client(transport=httpx.MockTransport(handler)), max_retries=0)
    return client, requests


TOOL_TURN = message([
    {"type": "thinking", "thinking": "Need the squat numbers.", "signature": "sig"},
    {"type": "tool_use", "id": "tu_1", "name": "compute_training_stats", "input": {"stat": "e1rm_history", "exercise": "Back Squat"}},
    {"type": "tool_use", "id": "tu_2", "name": "get_profile", "input": {}},
], "tool_use", 1)
FINAL_TURN = message([{"type": "text", "text": "Your squat e1RM went from 116.7 to 137.1 kg."}], "end_turn", 2)


def test_two_turn_run(tmp_path):
    client, reqs = fake_client([TOOL_TURN, FINAL_TURN])
    t = run_agent("How is my squat?", client=client, transcripts_dir=tmp_path, plans_dir=tmp_path)

    assert t["stop_reason"] == "end_turn" and t["error"] is None
    assert t["turn_count"] == 2
    assert t["final_text"].startswith("Your squat")
    assert [c["name"] for c in t["tool_calls"]] == ["compute_training_stats", "get_profile"]
    assert all(not c["is_error"] for c in t["tool_calls"])
    assert t["usage"]["total"]["input_tokens"] == 200
    assert t["git"]["commit_sha"]
    assert json.loads((tmp_path / f"{t['run_id']}.json").read_text())["run_id"] == t["run_id"]

    # The request the SDK actually sent.
    first, second = reqs
    assert first["model"] == "claude-opus-5-5"
    assert first["thinking"]["type"] == "adaptive"
    assert {tool["name"] for tool in first["tools"]} >= {"get_profile", "save_plan"}
    # Second request replays the assistant turn unchanged (thinking included)...
    assert second["messages"][1]["content"][0]["type"] == "thinking"
    # ...and returns both tool results in ONE user message.
    results = second["messages"][2]["content"]
    assert [r["tool_use_id"] for r in results] == ["tu_1", "tu_2"]


def test_fail_tools_marks_errors(tmp_path):
    client, reqs = fake_client([TOOL_TURN, FINAL_TURN])
    t = run_agent("x", client=client, fail_tools=["get_profile"], save=False)
    errs = {c["name"]: c["is_error"] for c in t["tool_calls"]}
    assert errs == {"compute_training_stats": False, "get_profile": True}
    assert reqs[1]["messages"][2]["content"][1]["is_error"] is True


def test_max_turns_stops(tmp_path):
    client, _ = fake_client([TOOL_TURN] * 3)
    t = run_agent("x", client=client, max_turns=3, save=False)
    assert t["stop_reason"] == "max_turns" and t["turn_count"] == 3


def test_api_error_is_recorded(tmp_path):
    client = anthropic.Anthropic(api_key="test", base_url="http://fake", max_retries=0,
                                 http_client=httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(500, json={"type": "error", "error": {"type": "api_error", "message": "boom"}}))))
    t = run_agent("x", client=client, save=False)
    assert t["stop_reason"] == "api_error" and "boom" in t["error"]
