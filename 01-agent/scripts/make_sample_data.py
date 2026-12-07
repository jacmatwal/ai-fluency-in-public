"""Generate the synthetic athlete log the coach agent reads.

Everything here is made up. The athlete does not exist. The data is generated
from a fixed seed so every run produces the same file, which matters for evals:
a grader can only check "the squat went from X to Y" if X and Y never change.

Run from the 01-agent folder:
    python scripts/make_sample_data.py
"""

import json
import random
from datetime import date, timedelta
from pathlib import Path

SEED = 7
START = date(2026, 9, 7)  # a Monday
WEEKS = 12
OUT = Path(__file__).resolve().parent.parent / "data" / "athlete.json"

rng = random.Random(SEED)

PROFILE = {
    "name": "Sam (synthetic athlete)",
    "age": 34,
    "sex": "male",
    "height_cm": 180,
    "training_age_years": 1.5,
    "goal": "Get stronger on the big lifts while keeping conditioning up and slowly losing a little fat.",
    "days_available": ["Mon", "Tue", "Wed", "Fri", "Sat"],
    "session_length_minutes": 60,
    "equipment": ["barbell", "squat rack", "flat bench", "dumbbells up to 40 kg", "pull-up bar", "rowing machine"],
    "max_hr_measured": 188,
    "injuries_or_limits": "Left shoulder gets cranky with high-volume overhead pressing.",
}

# The exercise library the coach is allowed to program from. Some entries need
# equipment Sam does not have, on purpose: a good plan must not use them.
EXERCISES = [
    {"name": "Back Squat", "muscles": ["quads", "glutes"], "equipment": "barbell + squat rack"},
    {"name": "Front Squat", "muscles": ["quads", "glutes"], "equipment": "barbell + squat rack"},
    {"name": "Deadlift", "muscles": ["hamstrings", "glutes", "back"], "equipment": "barbell"},
    {"name": "Romanian Deadlift", "muscles": ["hamstrings", "glutes"], "equipment": "barbell"},
    {"name": "Bench Press", "muscles": ["chest", "triceps"], "equipment": "barbell + flat bench"},
    {"name": "Incline Dumbbell Press", "muscles": ["chest", "shoulders"], "equipment": "dumbbells + adjustable bench"},
    {"name": "Dumbbell Bench Press", "muscles": ["chest", "triceps"], "equipment": "dumbbells + flat bench"},
    {"name": "Overhead Press", "muscles": ["shoulders", "triceps"], "equipment": "barbell + squat rack"},
    {"name": "Barbell Row", "muscles": ["back", "biceps"], "equipment": "barbell"},
    {"name": "Dumbbell Row", "muscles": ["back", "biceps"], "equipment": "dumbbells + flat bench"},
    {"name": "Pull-up", "muscles": ["back", "biceps"], "equipment": "pull-up bar"},
    {"name": "Lat Pulldown", "muscles": ["back", "biceps"], "equipment": "cable machine"},
    {"name": "Leg Press", "muscles": ["quads", "glutes"], "equipment": "leg press machine"},
    {"name": "Walking Lunge", "muscles": ["quads", "glutes"], "equipment": "dumbbells"},
    {"name": "Dumbbell Curl", "muscles": ["biceps"], "equipment": "dumbbells"},
    {"name": "Cable Triceps Pushdown", "muscles": ["triceps"], "equipment": "cable machine"},
    {"name": "Hanging Knee Raise", "muscles": ["core"], "equipment": "pull-up bar"},
    {"name": "Plank", "muscles": ["core"], "equipment": "none"},
]


def r25(x):
    """Round to the nearest 2.5 kg, the smallest jump with standard plates."""
    return round(x / 2.5) * 2.5


def strength_sets(name, weight, target_reps, n_sets, fail_chance=0.0):
    sets = []
    for _ in range(n_sets):
        reps = target_reps
        if fail_chance and rng.random() < fail_chance:
            reps = target_reps - rng.choice([1, 1, 2])
        sets.append({"exercise": name, "weight_kg": weight, "reps": reps})
    return sets


def main():
    workouts = []
    # Working weights. Bench stalls at 82.5 from week 6 on, which is the kind of
    # thing a coach should notice. Week 7 is a deload. Week 9 Sam is sick.
    squat, bench, dead, ohp, row = 100.0, 75.0, 130.0, 50.0, 65.0
    session_a = True
    for week in range(WEEKS):
        monday = START + timedelta(weeks=week)
        deload = week == 6
        sick = week == 8
        for offset, kind in [(0, "strength"), (1, "row"), (2, "strength"), (4, "strength"), (5, "run")]:
            day = monday + timedelta(days=offset)
            if sick and offset in (0, 1, 2):
                continue
            if kind == "strength":
                f = 0.85 if deload else 1.0
                if session_a:
                    sets = (
                        strength_sets("Back Squat", r25(squat * f), 5, 3)
                        + strength_sets("Bench Press", r25(bench * f), 5, 3, fail_chance=0.0 if bench < 82.5 or deload else 0.45)
                        + strength_sets("Barbell Row", r25(row * f), 8, 3)
                    )
                    if not deload:
                        squat += 1.25
                        bench = min(bench + 1.25, 82.5)
                        row += 0.6
                else:
                    pullup_reps = 6 + week // 3
                    sets = (
                        strength_sets("Deadlift", r25(dead * f), 5, 1 if not deload else 2)
                        + strength_sets("Overhead Press", r25(ohp * f), 5, 3, fail_chance=0.15)
                        + [{"exercise": "Pull-up", "weight_kg": 0, "reps": max(3, pullup_reps - i)} for i in range(3)]
                    )
                    if not deload:
                        dead += 2.5
                        ohp += 0.6
                session_a = not session_a
                workouts.append({"date": day.isoformat(), "type": "strength", "duration_min": rng.randint(52, 68), "sets": sets})
            elif kind == "row":
                base_split = 112.0 - week * 0.6 + (1.5 if sick else 0)
                intervals = [round(base_split + rng.uniform(-1.0, 1.5), 1) for _ in range(6)]
                workouts.append({
                    "date": day.isoformat(), "type": "engine", "modality": "row",
                    "session": "6 x 500 m, 2 min rest",
                    "split_sec_per_500m": intervals,
                    "avg_hr": rng.randint(160, 168), "duration_min": 32,
                })
            else:
                minutes = 40 + min(week, 8) * 2.5
                pace = round(6.35 - week * 0.03 + rng.uniform(-0.05, 0.05), 2)
                workouts.append({
                    "date": day.isoformat(), "type": "engine", "modality": "run",
                    "session": "Zone 2 run",
                    "duration_min": minutes, "distance_km": round(minutes / pace, 2),
                    "avg_pace_min_per_km": pace, "avg_hr": rng.randint(138, 146),
                })

    metrics = {"weight_kg": [], "body_fat_pct": [], "waist_cm": [], "resting_hr": [], "vo2max": []}
    for week in range(WEEKS):
        sunday = START + timedelta(weeks=week, days=6)
        metrics["weight_kg"].append({"date": sunday.isoformat(), "value": round(84.2 - week * 0.15 + rng.uniform(-0.4, 0.4), 1)})
        metrics["resting_hr"].append({"date": sunday.isoformat(), "value": 58 - week // 3 + rng.choice([-1, 0, 0, 1]) + (3 if week == 8 else 0)})
    for d, bf, waist in [("2026-09-06", 19.8, 89.5), ("2026-10-04", 19.1, 88.6), ("2026-11-01", 18.7, 88.0), ("2026-11-29", 18.2, 87.1)]:
        metrics["body_fat_pct"].append({"date": d, "value": bf, "method": "smart scale"})
        metrics["waist_cm"].append({"date": d, "value": waist})
    for d, v in [("2026-09-08", 44.1), ("2026-10-13", 45.6), ("2026-11-24", 46.8)]:
        metrics["vo2max"].append({"date": d, "value": v, "unit": "ml/kg/min", "method": "2 km row test, estimated"})

    data = {
        "_note": "Synthetic data generated by scripts/make_sample_data.py. Not a real person.",
        "log_start": START.isoformat(),
        "log_end": (START + timedelta(weeks=WEEKS, days=-1)).isoformat(),
        "profile": PROFILE,
        "exercise_library": EXERCISES,
        "workouts": workouts,
        "body_metrics": metrics,
    }
    OUT.write_text(json.dumps(data, indent=2) + "\n")
    print(f"Wrote {len(workouts)} workouts to {OUT}")


if __name__ == "__main__":
    main()
