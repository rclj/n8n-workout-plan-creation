"""Deploy the main workflow to one n8n environment through the n8n API.

Usage: python scripts/deploy.py staging|production COMMIT

Reads DEPLOY_MODE, N8N_BASE_URL, N8N_WORKFLOW_ID and N8N_API_KEY from the environment.
Without DEPLOY_MODE=real it only shows what it would do. Never creates or deletes workflows.
"""
import json
import os
import subprocess
import sys
import urllib.error
import urllib.request

WORKFLOW_FILE = "workflows/02-assessment-to-plan.json"
# Settings that the n8n API accepts. It refuses a request with any other.
SETTINGS = {
    "saveExecutionProgress", "saveManualExecutions", "saveDataErrorExecution",
    "saveDataSuccessExecution", "executionTimeout", "errorWorkflow", "timezone",
    "executionOrder", "callerPolicy", "callerIds", "timeSavedPerExecution", "availableInMCP",
}


class DeployError(Exception):
    pass


def needs_credentials(node, live_nodes):
    if node.get("parameters", {}).get("authentication", "none") != "none":
        return True
    return any(n["type"] == node["type"] and n.get("credentials") for n in live_nodes)


def merge(new, live):
    """The logic comes from Git. What belongs to one n8n environment stays as it is there."""
    live_by_id = {n["id"]: n for n in live["nodes"]}
    nodes, notes = [], []
    for node in new["nodes"]:
        node = json.loads(json.dumps(node))
        current = live_by_id.get(node["id"])
        if current is None:
            if needs_credentials(node, live["nodes"]):
                raise DeployError(
                    f"new node '{node['name']}' needs a credential: add it in n8n first, then deploy")
        else:
            for key in ("credentials", "webhookId"):
                if key in current:
                    node[key] = current[key]
            local = ["dataTableId"] + (["path"] if node["type"] == "n8n-nodes-base.webhook" else [])
            for key in local:
                kept = current.get("parameters", {}).get(key)
                if kept is not None and key in node["parameters"]:
                    if identity(kept) != identity(node["parameters"][key]):
                        notes.append(f"{node['name']}: kept this environment's {key}")
                    node["parameters"][key] = kept
        nodes.append(node)
    settings = {**live.get("settings", {}), **new.get("settings", {})}
    return {
        "name": live["name"],
        "nodes": nodes,
        "connections": new["connections"],
        "settings": {k: v for k, v in settings.items() if k in SETTINGS},
    }, notes


def identity(value):
    return value.get("value") if isinstance(value, dict) else value


def changes(before, after):
    old = {n["id"]: n for n in before["nodes"]}
    new = {n["id"]: n for n in after["nodes"]}
    lines = [f"+ {new[i]['name']}" for i in new if i not in old]
    lines += [f"- {old[i]['name']}" for i in old if i not in new]
    lines += [f"~ {new[i]['name']}" for i in new
              if i in old and new[i]["parameters"] != old[i].get("parameters", {})]
    if before["connections"] != after["connections"]:
        lines.append("~ connections")
    return lines


def call(method, url, key, body=None):
    request = urllib.request.Request(
        url, method=method, data=json.dumps(body).encode() if body else None,
        headers={"X-N8N-API-KEY": key, "Content-Type": "application/json", "Accept": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            return json.load(response)
    except urllib.error.HTTPError as error:
        raise DeployError(f"n8n answered {error.code}: {error.read().decode(errors='replace')[:300]}")
    except urllib.error.URLError as error:
        raise DeployError(f"could not reach n8n: {error.reason}")


def deploy(target, new, base_url, workflow_id, key):
    url = f"{base_url.rstrip('/')}/api/v1/workflows/{workflow_id}"
    live = call("GET", url, key)
    if target == "staging" and (live.get("active") or live.get("activeVersionId")):
        raise DeployError("the staging workflow is published: use an unpublished copy")

    body, notes = merge(new, live)
    for line in notes + (changes(live, body) or ["no changes in nodes or connections"]):
        print(f"  {line}")

    # If the workflow is published, n8n publishes the new version too.
    call("PUT", url, key, body)
    left = changes(call("GET", url, key), body)
    if left:
        raise DeployError(f"n8n is different from what was sent: {', '.join(left)}")
    print(f"  deployed to {target} and checked")


def main(argv):
    if len(argv) != 3 or argv[1] not in ("staging", "production"):
        sys.exit(__doc__)
    target, ref = argv[1:]
    commit = subprocess.run(["git", "rev-parse", "--verify", "--end-of-options", f"{ref}^{{commit}}"],
                            capture_output=True, text=True)
    if commit.returncode:
        raise DeployError(f"commit not found: {ref}")
    sha = commit.stdout.strip()
    new = json.loads(subprocess.run(["git", "show", f"{sha}:{WORKFLOW_FILE}"],
                                    capture_output=True, text=True, check=True).stdout)
    print(f"{target}: {new['name']} from commit {sha[:7]}, {len(new['nodes'])} nodes")

    if os.environ.get("DEPLOY_MODE") != "real":
        print("  SIMULATION: nothing was sent to n8n. Set DEPLOY_MODE=real to deploy.")
        return
    names = ("N8N_BASE_URL", "N8N_WORKFLOW_ID", "N8N_API_KEY")
    missing = [n for n in names if not os.environ.get(n)]
    if missing:
        raise DeployError(f"missing in the {target} environment: {', '.join(missing)}")
    deploy(target, new, *(os.environ[n] for n in names))


if __name__ == "__main__":
    try:
        main(sys.argv)
    except DeployError as error:
        sys.exit(f"DEPLOY FAILED: {error}")
