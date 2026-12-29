"""Tests for the deploy script, against a small fake of the n8n API."""
import json
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import deploy  # noqa: E402


def node(id, type="n8n-nodes-base.code", **extra):
    return {"id": id, "name": id, "type": type, "parameters": {}, **extra}


def table(value):
    return {"dataTableId": {"mode": "id", "value": value}}


NEW = {
    "name": "Plans", "connections": {"a": {}}, "settings": {"executionOrder": "v1"},
    "nodes": [node("a", parameters={"jsCode": "new"}), node("b", parameters=table("prod-table"))],
}
LIVE = {
    "name": "Plans (staging)", "active": False, "connections": {},
    "settings": {"errorWorkflow": "E1", "binaryMode": "separate"},
    "nodes": [node("a", parameters={"jsCode": "old"}, credentials={"x": {"id": "1"}}),
              node("b", parameters=table("test-table"))],
}


@pytest.fixture
def n8n():
    class Handler(BaseHTTPRequestHandler):
        def reply(self, status, body):
            self.send_response(status)
            self.end_headers()
            self.wfile.write(json.dumps(body).encode())

        def do_GET(self):
            ok = self.headers["X-N8N-API-KEY"] == "key" and self.path == "/api/v1/workflows/W1"
            self.reply(200 if ok else 401, self.server.workflow if ok else {"message": "unauthorized"})

        def do_PUT(self):
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            self.server.puts.append(body)
            self.server.workflow = {**self.server.workflow, **body}
            self.reply(200, self.server.workflow)

        def log_message(self, *args):
            pass

    server = HTTPServer(("127.0.0.1", 0), Handler)
    server.workflow, server.puts = json.loads(json.dumps(LIVE)), []
    server.url = f"http://127.0.0.1:{server.server_port}"
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield server
    server.shutdown()


def test_git_changes_the_logic_and_keeps_the_environment(n8n):
    deploy.deploy("staging", NEW, n8n.url, "W1", "key")
    sent = n8n.puts[0]
    assert sent["nodes"][0]["parameters"]["jsCode"] == "new"
    assert sent["nodes"][0]["credentials"] == {"x": {"id": "1"}}
    assert sent["nodes"][1]["parameters"] == table("test-table")
    assert sent["name"] == "Plans (staging)"
    assert sent["settings"] == {"errorWorkflow": "E1", "executionOrder": "v1"}


def test_published_workflow_is_refused_in_staging(n8n):
    n8n.workflow["active"] = True
    with pytest.raises(deploy.DeployError, match="unpublished"):
        deploy.deploy("staging", NEW, n8n.url, "W1", "key")
    assert not n8n.puts


def test_wrong_key_fails(n8n):
    with pytest.raises(deploy.DeployError, match="401"):
        deploy.deploy("production", NEW, n8n.url, "W1", "wrong")
    assert not n8n.puts


def test_new_node_without_credential_is_refused(n8n):
    extra = node("c", "n8n-nodes-base.httpRequest", parameters={"authentication": "genericCredentialType"})
    with pytest.raises(deploy.DeployError, match="needs a credential"):
        deploy.deploy("production", {**NEW, "nodes": NEW["nodes"] + [extra]}, n8n.url, "W1", "key")
    assert not n8n.puts


def test_nothing_is_sent_without_real_mode(n8n, monkeypatch, capsys):
    monkeypatch.chdir(ROOT)
    monkeypatch.delenv("DEPLOY_MODE", raising=False)
    monkeypatch.setenv("N8N_BASE_URL", n8n.url)
    monkeypatch.setenv("N8N_WORKFLOW_ID", "W1")
    monkeypatch.setenv("N8N_API_KEY", "key")
    deploy.main(["deploy.py", "production", "HEAD"])
    assert "SIMULATION" in capsys.readouterr().out and not n8n.puts
