"""Tests for the training rules. The code under test is read from the n8n workflow itself."""
import copy
import csv
import json
import textwrap
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
WORKFLOW = json.loads((ROOT / "workflows/02-assessment-to-plan.json").read_text(encoding="utf-8"))
CODE = next(n for n in WORKFLOW["nodes"] if n["name"] == "Validate plan (Python rules)")["parameters"]["pythonCode"]
with open(ROOT / "data/exercise_library.csv", encoding="utf-8", newline="") as f:
    LIBRARY = list(csv.DictReader(f))

scope = {}
exec("def rules(_items):\n" + textwrap.indent(CODE, "    "), scope)

CLIENT = {
    "goal": "fat_loss", "fitness_level": "beginner", "days_per_week": 2, "session_minutes": 45,
    "equipment": ["dumbbell", "resistance_band", "bench"], "injuries": ["knee"],
}


def exercise(exercise_id, sets=2):
    return {"exercise_id": exercise_id, "sets": sets, "reps": "8-10", "rest_seconds": 60}


GOOD_PLAN = {"sessions": [
    {"day": 1, "exercises": [exercise("EX007"), exercise("EX014"), exercise("EX020")]},
    {"day": 3, "exercises": [exercise("EX006"), exercise("EX016"), exercise("EX019")]},
]}


def run(plan, previous=None, **client):
    item = {"assessment": {**CLIENT, **client}, "plan": plan, "library": LIBRARY, "previous": previous}
    result = scope["rules"]([{"json": item}])[0]["json"]
    return result["valid"], {v["code"] for v in result["violations"]}, result


def with_first(new):
    plan = copy.deepcopy(GOOD_PLAN)
    plan["sessions"][0]["exercises"][0] = new
    return plan


def test_good_plan_passes():
    valid, codes, _ = run(GOOD_PLAN)
    assert valid and not codes


@pytest.mark.parametrize("bad, code", [
    (exercise("EX002"), "CONTRAINDICATED"),        # goblet squat with a knee injury
    (exercise("EX009"), "EQUIPMENT_UNAVAILABLE"),  # needs a kettlebell
    (exercise("EX024"), "LEVEL_TOO_HIGH"),         # advanced exercise for a beginner
    (exercise("EX999"), "UNKNOWN_EXERCISE"),       # invented by the model
    (exercise("EX007", sets=5), "SETS_OUT_OF_RANGE"),
])
def test_unsafe_exercise_is_blocked(bad, code):
    valid, codes, _ = run(with_first(bad))
    assert not valid and code in codes


def test_replacements_are_safe_for_the_client():
    _, _, result = run(with_first(exercise("EX009")))
    violation = next(v for v in result["violations"] if v["code"] == "EQUIPMENT_UNAVAILABLE")
    allowed = {"EX006", "EX007", "EX011"}  # the hinge exercises this client can do
    assert violation["suggested_substitutes"]
    assert {s.split()[0] for s in violation["suggested_substitutes"]} <= allowed


def test_empty_plan_is_blocked():
    """A failed library search once produced an empty plan without any error."""
    valid, codes, _ = run({"sessions": []})
    assert not valid and "SESSION_COUNT" in codes


def test_session_that_is_too_long_is_blocked():
    valid, codes, _ = run(GOOD_PLAN, session_minutes=10)
    assert not valid and "SESSION_TOO_LONG" in codes


def previous(sets=2, removed=()):
    return {"exercises": [{"id": "EX007", "sets": sets}], "trainer_removed_ids": list(removed)}


def test_follow_up_can_add_one_set_but_not_two():
    assert run(with_first(exercise("EX007", sets=3)), previous())[0]
    valid, codes, _ = run(with_first(exercise("EX007", sets=4)), previous())
    assert not valid and "PROGRESSION_TOO_STEEP" in codes


def test_exercise_the_trainer_removed_stays_out():
    valid, codes, _ = run(with_first(exercise("EX011")), previous(removed=["EX011"]))
    assert not valid and "TRAINER_REMOVED_EXERCISE" in codes
