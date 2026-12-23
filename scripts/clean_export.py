"""Clean a workflow downloaded from n8n so it can be committed.

Usage: python scripts/clean_export.py DOWNLOADED.json workflows/02-assessment-to-plan.json

Keeps what the workflow does. Drops credentials, webhook IDs, test data and
instance details, which belong to one n8n instance and not in Git.
"""
import json
import sys
from pathlib import Path


def clean(workflow):
    nodes = [
        {k: v for k, v in node.items() if k not in ("credentials", "webhookId")}
        for node in workflow["nodes"]
    ]
    return {
        "name": workflow["name"],
        "nodes": nodes,
        "connections": workflow["connections"],
        "settings": {"executionOrder": workflow.get("settings", {}).get("executionOrder", "v1")},
        "pinData": {},
    }


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    source = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    text = json.dumps(clean(source), indent=2, ensure_ascii=False) + "\n"
    Path(sys.argv[2]).write_text(text, encoding="utf-8")
    print(f"wrote {sys.argv[2]}")
