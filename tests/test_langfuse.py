"""Runs the 'Build Langfuse trace' node in Node.js and checks what would be sent."""
import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WORKFLOW = json.loads((ROOT / "workflows/02-assessment-to-plan.json").read_text(encoding="utf-8"))
CODE = next(n for n in WORKFLOW["nodes"] if n["name"] == "Build Langfuse trace")["parameters"]["jsCode"]

RUN = {
    "request_id": "C-1:2027-01-01", "attempt": 1, "reviewer_round": 0, "initial_violations": 0,
    "started_at": 1000, "agent_ended_at": 2000, "validated_at": 2100,
    "assessment": {
        "client_id": "C-1", "name": "Marta Silva", "goal": "fat_loss", "injuries": ["knee"],
        "notes": "PRIVATE NOTE", "progress": {"client_feedback": "PRIVATE FEEDBACK"},
    },
    "plan": {"plan_name": "Plan for Marta Silva", "sessions": []},
    "searches": [{"query": "squat", "exercise_ids": []}, {"query": "row", "exercise_ids": ["EX020"]}],
    "validation": {"valid": True, "error_count": 0, "violations": []},
    "judge": {"overall": 4, "issues": ["Marta may need variety"]},
}

HARNESS = """
const run = %s;
const $json = run, $execution = { id: '1' };
const $ = name => ({ all: (output, index) => { if (index > 0) throw new Error('no run'); return [{ json: run }]; } });
const main = () => { %s };
console.log(JSON.stringify(main()[0].json));
"""


def build():
    script = HARNESS % (json.dumps(RUN), CODE)
    out = subprocess.run(["node", "-"], input=script, capture_output=True, text=True, check=True)
    return json.loads(out.stdout)


def test_no_personal_data_is_sent():
    sent = json.dumps(build())
    for private in ("Marta", "Silva", "PRIVATE"):
        assert private not in sent
    assert "C-1" in sent


def test_empty_search_is_flagged():
    spans = build()["otlp"]["resourceSpans"][0]["scopeSpans"][0]["spans"]
    searches = [s for s in spans if s["name"] == "exercise-library-search"]
    levels = [{a["key"]: a["value"]["stringValue"] for a in s["attributes"]}.get("langfuse.observation.level") for s in searches]
    assert levels == ["WARNING", None]


def test_scores():
    scores = {s["name"]: s["value"] for s in build()["scores"]}
    assert scores["judge_overall"] == 4
    assert scores["exercises_retrieved"] == 1
