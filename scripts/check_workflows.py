"""Check the exported n8n workflows. Exits with 1 if any of them is unsafe to deploy."""
import json
import re
import sys
from pathlib import Path

WORKFLOWS = Path(__file__).resolve().parent.parent / "workflows"
SECRETS = re.compile(
    r"sk-lf-[\w-]{8,}|sk-[A-Za-z0-9_-]{20,}|sb_secret_\w{10,}|AIza[\w-]{20,}"
    r"|eyJ[\w-]{20,}\.[\w-]{10,}|Bearer\s+[\w.-]{20,}"
)
MODEL_NODES = {"@n8n/n8n-nodes-langchain.agent", "@n8n/n8n-nodes-langchain.chainLlm"}
HTTP_NODE = "n8n-nodes-base.httpRequest"
RULE_NODES = ("Validate plan (Python rules)", "Re-validate final plan (Python rules)")


def check(workflow):
    errors = []
    nodes = {n["name"]: n for n in workflow["nodes"]}
    if len(nodes) != len(workflow["nodes"]):
        errors.append("two nodes share the same name")

    for source, kinds in workflow["connections"].items():
        targets = [c["node"] for outputs in kinds.values() for out in outputs for c in out or []]
        for name in [source, *targets]:
            if name not in nodes:
                errors.append(f"connection uses a missing node: {name}")

    if SECRETS.search(json.dumps(workflow)):
        errors.append("looks like a key is written in the workflow")
    if workflow.get("pinData"):
        errors.append("contains pinned test data")

    for name, node in nodes.items():
        if "credentials" in node or "webhookId" in node:
            errors.append(f"{name}: run scripts/clean_export.py before committing")
        if node["type"] in MODEL_NODES and not node.get("retryOnFail"):
            errors.append(f"{name}: model call has no retry")
        if node["type"] == HTTP_NODE:
            if not node.get("retryOnFail"):
                errors.append(f"{name}: HTTP call has no retry")
            if node.get("parameters", {}).get("authentication", "none") == "none":
                errors.append(f"{name}: HTTP call has no authentication")

    if all(name in nodes for name in RULE_NODES):
        first, second = (nodes[n]["parameters"]["pythonCode"] for n in RULE_NODES)
        if first != second:
            errors.append("the two Python rules nodes are different")
    return errors


def main():
    failed = False
    for path in sorted(WORKFLOWS.glob("*.json")):
        errors = check(json.loads(path.read_text(encoding="utf-8")))
        print(f"{'FAIL' if errors else 'ok  '} {path.name}")
        for error in errors:
            print(f"     - {error}")
        failed = failed or bool(errors)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
