import json

import pytest

from coach.tools import ToolError, epley, load_data, run_tool, validate, SCHEMAS


@pytest.fixture
def data():
    return load_data()


@pytest.fixture
def ctx(tmp_path):
    return {"run_id": "test", "plans_dir": tmp_path, "saved_plans": []}


def call(name, inp, data, ctx, **kw):
    text, is_error = run_tool(name, inp, data, ctx, **kw)
    return (json.loads(text) if not is_error else text), is_error


def test_epley():
    assert epley(100, 5) == pytest.approx(116.6667, rel=1e-4)
    assert epley(140, 1) == 140


def test_e1rm_history_squat(data, ctx):
    out, err = call("compute_training_stats", {"stat": "e1rm_history", "exercise": "Back Squat"}, data, ctx)
    assert not err
    assert out["first_e1rm_kg"] == 116.7  # 100 kg x 5 on 2026-09-07
    assert out["sessions"][0]["date"] == "2026-09-07"
    assert out["latest_e1rm_kg"] == round(117.5 * (1 + 5 / 30), 1)
    assert out["change_pct"] == round((out["latest_e1rm_kg"] - 116.7) / 116.7 * 100, 1)


def test_e1rm_date_window(data, ctx):
    out, _ = call("compute_training_stats", {"stat": "e1rm_history", "exercise": "Deadlift",
                                              "start_date": "2026-11-01", "end_date": "2026-11-30"}, data, ctx)
    assert all(s["date"] >= "2026-11-01" for s in out["sessions"])


def test_hr_zones(data, ctx):
    out, err = call("compute_training_stats", {"stat": "hr_zones"}, data, ctx)
    assert not err
    rhr, mx = out["resting_hr"], out["max_hr"]
    assert out["zones"][1]["low_bpm"] == round(rhr + 0.6 * (mx - rhr))
    assert len(out["zones"]) == 5


def test_weekly_volume_counts_each_muscle(data, ctx):
    out, _ = call("compute_training_stats", {"stat": "weekly_volume", "start_date": "2026-09-07", "end_date": "2026-09-13"}, data, ctx)
    wk = out["weeks"][0]
    # Week 1: two A sessions (3 squat, 3 bench, 3 row each) and one B session.
    assert wk["sets_per_muscle"]["quads"] == 6
    assert wk["sets_per_muscle"]["chest"] == 6


def test_unknown_exercise_is_a_helpful_error(data, ctx):
    out, err = call("get_workouts", {"start_date": "2026-09-01", "end_date": "2026-12-01", "exercise": "Squat"}, data, ctx)
    assert err and "Back Squat" in out


def test_bad_input_rejected(data, ctx):
    _, err = call("get_workouts", {"start_date": "Sept 1"}, data, ctx)
    assert err
    with pytest.raises(ToolError):
        validate(SCHEMAS["get_body_metrics"], {"metric": "bmi"})


def test_fail_tools(data, ctx):
    out, err = call("get_profile", {}, data, ctx, fail_tools=["get_profile"])
    assert err and "unavailable" in out


def test_save_plan_enriches_and_writes(data, ctx, tmp_path):
    plan = {
        "title": "Test Block", "start_date": "2026-12-07", "rationale": "test",
        "weeks": [{"week": 1, "sessions": [{"day": "Mon", "exercises": [
            {"exercise": "Back Squat", "sets": 3, "reps": 5, "load_kg": 110, "rest_seconds": 180}]}]}],
    }
    out, err = call("save_plan", plan, data, ctx)
    assert not err
    saved = json.loads((tmp_path / f"{out['plan_id']}.json").read_text())
    ex = saved["weeks"][0]["sessions"][0]["exercises"][0]
    assert ex["muscles"] == ["quads", "glutes"] and ex["equipment"] == "barbell + squat rack"
    assert ctx["saved_plans"][0]["plan_id"] == out["plan_id"]
