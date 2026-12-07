"""The coach's tools: what each one is called, what it takes, and what it does.

A tool has two halves:

1. A definition the model reads: a name, a plain-English description, and a
   JSON Schema for its input. This is all the model knows about the tool, so the
   description is effectively part of the prompt.
2. A Python function that actually runs when the model asks for it.

The model never runs code. It writes "please call get_workouts with these
arguments", our loop runs the function, and we hand the result back as text.
"""

import json
import re
from datetime import date
from pathlib import Path

DATA_FILE = Path(__file__).resolve().parent.parent / "data" / "athlete.json"

MAX_SESSIONS_RETURNED = 40  # keep tool results from flooding the context window


class ToolError(Exception):
    """A problem the model should hear about and can fix (bad date, unknown exercise)."""


def load_data(path=DATA_FILE):
    return json.loads(Path(path).read_text())


# ---------------------------------------------------------------------------
# Tool definitions: this is what gets sent to the API in the `tools` field.
# ---------------------------------------------------------------------------

DATE = {"type": "string", "description": "ISO date, YYYY-MM-DD."}

TOOL_DEFINITIONS = [
    {
        "name": "get_profile",
        "description": (
            "Get the athlete's profile: age, goal, training age, which days they can train, "
            "session length, the equipment they have, injuries, measured max heart rate, "
            "and the exercise library you may program from (each exercise lists its muscle "
            "groups and the equipment it needs). Call this before writing any plan."
        ),
        "input_schema": {"type": "object", "properties": {}, "additionalProperties": False},
    },
    {
        "name": "get_workouts",
        "description": (
            "Get logged workouts between two dates (inclusive). Strength sessions list every set "
            "as exercise, weight_kg and reps (weight_kg 0 means bodyweight). Engine sessions are "
            "rows (500 m interval splits in seconds) and Zone 2 runs (duration, distance, pace, "
            "average heart rate). Optionally filter to one exercise name or one session type. "
            f"Returns at most {MAX_SESSIONS_RETURNED} sessions; narrow the dates if truncated."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "start_date": DATE,
                "end_date": DATE,
                "exercise": {"type": "string", "description": "Exact exercise name, e.g. 'Back Squat'. Strength only."},
                "session_type": {"type": "string", "enum": ["strength", "engine"]},
            },
            "required": ["start_date", "end_date"],
            "additionalProperties": False,
        },
    },
    {
        "name": "get_body_metrics",
        "description": (
            "Get one body metric over time. weight_kg and resting_hr are weekly (Sundays). "
            "body_fat_pct and waist_cm are monthly. vo2max is from periodic 2 km row tests, in "
            "ml/kg/min. Dates are optional; leave them out to get the whole history."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "metric": {"type": "string", "enum": ["weight_kg", "body_fat_pct", "waist_cm", "resting_hr", "vo2max"]},
                "start_date": DATE,
                "end_date": DATE,
            },
            "required": ["metric"],
            "additionalProperties": False,
        },
    },
    {
        "name": "compute_training_stats",
        "description": (
            "Do training math exactly instead of estimating it. Always use this for numbers you "
            "report; do not compute them yourself.\n"
            "stat='e1rm_history' (needs exercise): for each session, the best estimated one-rep "
            "max across its sets using the Epley formula, e1RM = weight_kg * (1 + reps / 30), "
            "with a 1-rep set counting as its own weight; rounded to 0.1 kg. Also returns first, "
            "latest and best e1RM and the change from first to latest in kg and percent.\n"
            "stat='weekly_volume': for each Monday-to-Sunday week, the number of working sets per "
            "muscle group (a set counts once for every muscle group its exercise lists in the "
            "exercise library) and total tonnage (sum of weight_kg * reps).\n"
            "stat='hr_zones': five heart-rate zones by the Karvonen method, "
            "zone bound = resting_hr + pct * (max_hr - resting_hr), for 50-60, 60-70, 70-80, "
            "80-90 and 90-100 percent, rounded to whole bpm. Uses the profile's measured max HR "
            "and the most recent resting HR on or before end_date."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "stat": {"type": "string", "enum": ["e1rm_history", "weekly_volume", "hr_zones"]},
                "exercise": {"type": "string", "description": "Exercise name. Required for e1rm_history."},
                "start_date": DATE,
                "end_date": DATE,
            },
            "required": ["stat"],
            "additionalProperties": False,
        },
    },
    {
        "name": "save_plan",
        "description": (
            "Save a training plan as structured data so it can be read back and checked. Each week "
            "lists its sessions; each session lists exercises with sets, reps, load and rest. Use "
            "exercise names exactly as they appear in the profile's exercise library. load_kg is "
            "the working weight (0 for bodyweight, null only if you truly cannot set one). The tool "
            "fills in each exercise's muscle groups and equipment from the library. Returns the "
            "saved plan id and file path."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "title": {"type": "string"},
                "start_date": DATE,
                "rationale": {"type": "string", "description": "Why the plan looks the way it does, in a few sentences."},
                "weeks": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "week": {"type": "integer", "description": "1-based week number."},
                            "focus": {"type": "string"},
                            "sessions": {
                                "type": "array",
                                "items": {
                                    "type": "object",
                                    "properties": {
                                        "day": {"type": "string", "enum": ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]},
                                        "name": {"type": "string"},
                                        "exercises": {
                                            "type": "array",
                                            "items": {
                                                "type": "object",
                                                "properties": {
                                                    "exercise": {"type": "string"},
                                                    "sets": {"type": "integer"},
                                                    "reps": {"type": "integer"},
                                                    "load_kg": {"type": ["number", "null"]},
                                                    "rest_seconds": {"type": "integer"},
                                                    "notes": {"type": "string"},
                                                },
                                                "required": ["exercise", "sets", "reps", "load_kg", "rest_seconds"],
                                                "additionalProperties": False,
                                            },
                                        },
                                    },
                                    "required": ["day", "exercises"],
                                    "additionalProperties": False,
                                },
                            },
                        },
                        "required": ["week", "sessions"],
                        "additionalProperties": False,
                    },
                },
            },
            "required": ["title", "start_date", "rationale", "weeks"],
            "additionalProperties": False,
        },
    },
]


# ---------------------------------------------------------------------------
# Input checking. The API usually sends well-formed input, but "usually" is not
# "always", so we check before running anything and send back a clear error.
# ---------------------------------------------------------------------------

_JSON_TYPES = {
    "object": dict, "array": list, "string": str, "integer": int,
    "number": (int, float), "boolean": bool, "null": type(None),
}


def validate(schema, value, path="input"):
    """A small JSON Schema checker covering just the keywords our tools use."""
    types = schema.get("type")
    if types:
        types = types if isinstance(types, list) else [types]
        ok = any(
            isinstance(value, _JSON_TYPES[t]) and not (t in ("integer", "number") and isinstance(value, bool))
            for t in types
        )
        if not ok:
            raise ToolError(f"{path} should be {' or '.join(types)}, got {type(value).__name__}")
    if "enum" in schema and value not in schema["enum"]:
        raise ToolError(f"{path} must be one of {schema['enum']}, got {value!r}")
    if isinstance(value, dict):
        props = schema.get("properties", {})
        for key in schema.get("required", []):
            if key not in value:
                raise ToolError(f"{path} is missing required field '{key}'")
        if schema.get("additionalProperties") is False:
            extra = set(value) - set(props)
            if extra:
                raise ToolError(f"{path} has unknown field(s): {sorted(extra)}")
        for key, sub in value.items():
            if key in props:
                validate(props[key], sub, f"{path}.{key}")
    if isinstance(value, list) and "items" in schema:
        for i, item in enumerate(value):
            validate(schema["items"], item, f"{path}[{i}]")
    if schema is DATE:  # every date field shares this exact schema object
        parse_date(value, path)


def parse_date(text, label="date"):
    if not isinstance(text, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", text):
        raise ToolError(f"{label} must be YYYY-MM-DD, got {text!r}")
    try:
        return date.fromisoformat(text)
    except ValueError as e:
        raise ToolError(f"{label} is not a real date: {text!r}") from e


# ---------------------------------------------------------------------------
# Tool implementations. Each takes the data and the model's input dict and
# returns something JSON-serializable.
# ---------------------------------------------------------------------------

def _in_range(d, start, end):
    return (start is None or d >= start) and (end is None or d <= end)


def _range(inp):
    start = parse_date(inp["start_date"], "start_date") if inp.get("start_date") else None
    end = parse_date(inp["end_date"], "end_date") if inp.get("end_date") else None
    if start and end and start > end:
        raise ToolError("start_date is after end_date")
    return start, end


def _library(data):
    return {e["name"]: e for e in data["exercise_library"]}


def _check_exercise(data, name):
    lib = _library(data)
    if name not in lib:
        close = [n for n in lib if name.lower() in n.lower() or n.lower() in name.lower()]
        hint = f" Did you mean {close}?" if close else f" Known exercises: {sorted(lib)}"
        raise ToolError(f"Unknown exercise {name!r}.{hint}")


def get_profile(data, inp, ctx):
    return {
        "profile": data["profile"],
        "exercise_library": data["exercise_library"],
        "log_covers": {"start": data["log_start"], "end": data["log_end"]},
    }


def get_workouts(data, inp, ctx):
    start, end = _range(inp)
    exercise = inp.get("exercise")
    if exercise:
        _check_exercise(data, exercise)
    out = []
    for w in data["workouts"]:
        if not _in_range(date.fromisoformat(w["date"]), start, end):
            continue
        if inp.get("session_type") and w["type"] != inp["session_type"]:
            continue
        if exercise:
            if w["type"] != "strength":
                continue
            sets = [s for s in w["sets"] if s["exercise"] == exercise]
            if not sets:
                continue
            w = {**w, "sets": sets}
        out.append(w)
    truncated = len(out) > MAX_SESSIONS_RETURNED
    return {
        "count": len(out),
        "truncated": truncated,
        "sessions": out[:MAX_SESSIONS_RETURNED],
    }


def get_body_metrics(data, inp, ctx):
    start, end = _range(inp)
    series = [p for p in data["body_metrics"][inp["metric"]] if _in_range(date.fromisoformat(p["date"]), start, end)]
    return {"metric": inp["metric"], "points": series}


def epley(weight, reps):
    return float(weight) if reps == 1 else weight * (1 + reps / 30)


def compute_training_stats(data, inp, ctx):
    start, end = _range(inp)
    stat = inp["stat"]
    in_window = [w for w in data["workouts"] if _in_range(date.fromisoformat(w["date"]), start, end)]

    if stat == "e1rm_history":
        name = inp.get("exercise")
        if not name:
            raise ToolError("e1rm_history needs an exercise")
        _check_exercise(data, name)
        history = []
        for w in in_window:
            sets = [s for s in w.get("sets", []) if s["exercise"] == name and s["reps"] > 0 and s["weight_kg"] > 0]
            if sets:
                best = max(sets, key=lambda s: epley(s["weight_kg"], s["reps"]))
                history.append({
                    "date": w["date"], "e1rm_kg": round(epley(best["weight_kg"], best["reps"]), 1),
                    "from_set": f"{best['weight_kg']} kg x {best['reps']}",
                })
        if not history:
            return {"exercise": name, "sessions": [], "note": "No loaded sets in this window."}
        first, last = history[0]["e1rm_kg"], history[-1]["e1rm_kg"]
        return {
            "exercise": name, "formula": "Epley: weight * (1 + reps/30)", "sessions": history,
            "first_e1rm_kg": first, "latest_e1rm_kg": last,
            "best_e1rm_kg": max(h["e1rm_kg"] for h in history),
            "change_kg": round(last - first, 1),
            "change_pct": round((last - first) / first * 100, 1),
        }

    if stat == "weekly_volume":
        lib = _library(data)
        weeks = {}
        for w in in_window:
            if w["type"] != "strength":
                continue
            d = date.fromisoformat(w["date"])
            monday = date.fromordinal(d.toordinal() - d.weekday()).isoformat()
            wk = weeks.setdefault(monday, {"week_of": monday, "sets_per_muscle": {}, "tonnage_kg": 0.0})
            for s in w["sets"]:
                for m in lib[s["exercise"]]["muscles"]:
                    wk["sets_per_muscle"][m] = wk["sets_per_muscle"].get(m, 0) + 1
                wk["tonnage_kg"] += s["weight_kg"] * s["reps"]
        for wk in weeks.values():
            wk["tonnage_kg"] = round(wk["tonnage_kg"], 1)
        return {"weeks": sorted(weeks.values(), key=lambda x: x["week_of"])}

    if stat == "hr_zones":
        max_hr = data["profile"]["max_hr_measured"]
        rhr_points = [p for p in data["body_metrics"]["resting_hr"] if end is None or date.fromisoformat(p["date"]) <= end]
        if not rhr_points:
            raise ToolError("No resting heart rate recorded on or before end_date")
        rhr = rhr_points[-1]
        reserve = max_hr - rhr["value"]
        bands = [(1, 0.5, 0.6), (2, 0.6, 0.7), (3, 0.7, 0.8), (4, 0.8, 0.9), (5, 0.9, 1.0)]
        return {
            "method": "Karvonen: resting_hr + pct * (max_hr - resting_hr)",
            "max_hr": max_hr, "resting_hr": rhr["value"], "resting_hr_date": rhr["date"],
            "zones": [
                {"zone": z, "low_bpm": round(rhr["value"] + lo * reserve), "high_bpm": round(rhr["value"] + hi * reserve)}
                for z, lo, hi in bands
            ],
        }

    raise ToolError(f"Unknown stat {stat!r}")


def save_plan(data, inp, ctx):
    lib = _library(data)
    parse_date(inp["start_date"], "start_date")
    if not 1 <= len(inp["weeks"]) <= 12:
        raise ToolError("A plan must have between 1 and 12 weeks")
    weeks = []
    for wk in inp["weeks"]:
        sessions = []
        for sess in wk["sessions"]:
            exercises = []
            for ex in sess["exercises"]:
                _check_exercise(data, ex["exercise"])
                if ex["sets"] < 1 or ex["reps"] < 1 or ex["rest_seconds"] < 0:
                    raise ToolError(f"{ex['exercise']}: sets and reps must be at least 1, rest at least 0")
                info = lib[ex["exercise"]]
                exercises.append({**ex, "muscles": info["muscles"], "equipment": info["equipment"]})
            sessions.append({**sess, "exercises": exercises})
        weeks.append({**wk, "sessions": sessions})

    plans_dir = Path(ctx["plans_dir"])
    plans_dir.mkdir(parents=True, exist_ok=True)
    slug = re.sub(r"[^a-z0-9]+", "-", inp["title"].lower()).strip("-")[:40] or "plan"
    plan_id = f"{ctx['run_id']}-{slug}"
    plan = {"plan_id": plan_id, **inp, "weeks": weeks}
    path = plans_dir / f"{plan_id}.json"
    path.write_text(json.dumps(plan, indent=2) + "\n")
    ctx["saved_plans"].append(plan)
    n_sessions = sum(len(w["sessions"]) for w in weeks)
    return {"saved": True, "plan_id": plan_id, "path": str(path), "weeks": len(weeks), "sessions": n_sessions}


TOOL_FUNCTIONS = {
    "get_profile": get_profile,
    "get_workouts": get_workouts,
    "get_body_metrics": get_body_metrics,
    "compute_training_stats": compute_training_stats,
    "save_plan": save_plan,
}
SCHEMAS = {t["name"]: t["input_schema"] for t in TOOL_DEFINITIONS}


def run_tool(name, tool_input, data, ctx, fail_tools=()):
    """Run one tool call. Returns (result_text, is_error). Never raises."""
    if name not in TOOL_FUNCTIONS:
        return f"Error: there is no tool called {name!r}.", True
    if name in fail_tools:
        # Used by evals to check the agent admits a tool failed instead of inventing data.
        return f"Error: {name} is temporarily unavailable (the data service did not respond).", True
    try:
        validate(SCHEMAS[name], tool_input)
        result = TOOL_FUNCTIONS[name](data, tool_input, ctx)
        return json.dumps(result), False
    except ToolError as e:
        return f"Error: {e}", True
    except Exception as e:  # a bug in our code, not the model's fault; still report it, don't crash the run
        return f"Error: internal tool failure ({type(e).__name__}: {e})", True
