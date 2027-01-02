"""Production-role conversation integration tests; disposable synthetic database only."""
import os
import subprocess
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from uuid import uuid4

import psycopg
import pytest
from fastapi.testclient import TestClient

from apps.api.tests.test_workspace_db import tenants
from app.query_main import app
from app import query_service as query
from app.tenant import workspace_connection

pytestmark = pytest.mark.skipif(os.getenv("RUN_CONVERSATION_DB_TESTS") != "1",
                                reason="requires migration 008, restricted logins and dbt")


def create(client, prefix, headers):
    r = client.post(prefix, headers=headers)
    assert r.status_code == 201, r.text
    assert r.json()["version"] == 0 and r.json()["pending"] is None
    return prefix + "/" + r.json()["conversation_id"]


def send(client, path, headers, **body):
    body.setdefault("client_turn_id", str(uuid4()))
    return client.post(path + "/turns", headers=headers, json=body)


def clarify(intent="cashflow"):
    return dict(action="clarify", calls=[], intent=intent,
                missing_fields=["month"] if intent != "compare" else ["month", "previous_month"],
                reason=None)


def execute(name="cashflow", **args):
    return dict(action="execute", calls=[dict(name=name, args=args)],
                intent=None, missing_fields=[], reason=None)


def test_clarification_history_and_owner_isolation(tenants, monkeypatch):
    identity, users, ws, headers, digests, accounts, _ = tenants
    # Make user 2 a member of workspace 1 to test true per-user isolation.
    with psycopg.connect(os.environ["DATABASE_URL"]) as admin:
        admin.execute("INSERT INTO identity.memberships(user_id,workspace_id,role) VALUES (%s,%s,'member')",
                      (users[1], ws[0]))
    subprocess.run(["dbt", "build", "--project-dir", "dbt", "--profiles-dir", "dbt"],
                   check=True, timeout=300)
    client = TestClient(app)
    prefix = f"/v1/workspaces/{ws[0]}/conversations"
    path = create(client, prefix, headers[0])
    other = create(client, prefix, headers[1])
    own_second = create(client, prefix, headers[0])
    r = client.get(prefix, headers=headers[0], params={"limit": 1}).json()
    assert len(r["items"]) == 1 and r["next_before"]
    page2 = client.get(prefix, headers=headers[0], params={"before": r["next_before"]}).json()
    assert len(page2["items"]) == 1
    assert {r["items"][0]["conversation_id"], page2["items"][0]["conversation_id"]} == {
        path.split("/")[-1], own_second.split("/")[-1]}
    assert client.get(prefix, headers=headers[0], params={"before": other.split("/")[-1]}).status_code == 404
    assert len(client.get(prefix, headers=headers[1]).json()["items"]) == 1
    assert client.get(path, headers=headers[1]).status_code == 404
    assert client.get(path + "/turns", headers=headers[1]).status_code == 404
    assert client.get(path.replace(str(ws[0]), str(ws[1])), headers=headers[1]).status_code == 404

    calls = []
    mode = {"result": clarify()}
    def planner(system, data):
        calls.append(data)
        return mode["result"]
    monkeypatch.setattr(query, "planner", planner)
    assert send(client, path, headers[1], question="How much did I spend?",
                expected_version=0).status_code == 404
    assert not calls
    r = send(client, path, headers[0], question="How much did I spend?",
             account_id=str(accounts[0]), expected_version=0)
    assert r.status_code == 200, r.text
    assert r.json()["version"] == 1
    assert r.json()["pending"] == {"intent": "cashflow", "fields": ["month"]}
    assert r.json()["response"]["evidence"] == []
    # Restart the client: state must be in PostgreSQL, not process memory.
    client = TestClient(app)
    assert client.get(path, headers=headers[0]).json()["pending"]["fields"] == ["month"]
    assert send(client, path, headers[0], clarification={"month": "2026-01", "previous_month": "2025-12"},
                expected_version=1).status_code == 422
    assert send(client, path, headers[0], clarification={"month": "2026-01"},
                account_id=str(accounts[1]), expected_version=1).status_code == 422
    assert len(calls) == 1

    # Model attempts to change the tool, despite valid dates. No evidence/commit.
    mode["result"] = execute("spending", month="2026-01")
    r = send(client, path, headers[0], clarification={"month": "2026-01"}, expected_version=1)
    assert r.status_code == 502 and client.get(path, headers=headers[0]).json()["version"] == 1

    mode["result"] = execute(month="2026-01")
    retry = str(uuid4())
    r = send(client, path, headers[0], client_turn_id=retry,
             clarification={"month": "2026-01"}, expected_version=1)
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["version"] == 2 and data["pending"] is None
    assert data["response"]["status"] == "evidence_rendered"
    assert float(data["response"]["evidence"][0]["result"]["rows"][0]["expenses"]) == 25
    assert calls[-1]["question"].startswith("How much did I spend?")
    assert "month=2026-01" in calls[-1]["question"]
    assert str(accounts[0]) not in repr(calls[-1])
    n = len(calls)
    assert send(client, path, headers[0], client_turn_id=retry,
                clarification={"month": "2026-01"}, expected_version=1).json()["detail"]["code"] == "turn_already_committed"
    assert send(client, path, headers[0], question="Show spending", expected_version=1).json()["detail"]["code"] == "version_conflict"
    assert send(client, path, headers[0], clarification={"month": "2026-01"}, expected_version=2).json()["detail"]["code"] == "no_pending_clarification"
    assert len(calls) == n

    hist = client.get(path + "/turns", headers=headers[0], params={"limit": 1}).json()
    assert hist["items"][0]["turn_index"] == 1 and hist["next_after"] == 1
    hist2 = client.get(path + "/turns", headers=headers[0], params={"after": 1}).json()
    assert hist2["items"][0]["status"] == "evidence_rendered"
    assert hist2["items"][0]["clarification"]["month"] == "2026-01"
    assert not {"answer", "evidence", "citations"} & hist2["items"][0].keys()
    assert hist2["next_after"] is None
    # New question creates a fresh pending state; choose an account only at reply.
    mode["result"] = clarify("compare")
    r = send(client, path, headers[0], question="Compare my months", expected_version=2)
    assert r.status_code == 200 and r.json()["pending"]["fields"] == ["month", "previous_month"]
    assert send(client, path, headers[0], clarification={"month": "2026-01"},
                expected_version=3).status_code == 422
    mode["result"] = execute("compare", month="2025-12", previous_month="2026-01")
    r = send(client, path, headers[0], clarification={"month": "2026-01", "previous_month": "2025-12"},
             account_id=str(accounts[0]), expected_version=3)
    assert r.status_code == 502 and client.get(path, headers=headers[0]).json()["version"] == 3
    mode["result"] = execute("compare", month="2026-01", previous_month="2025-12")
    r = send(client, path, headers[0], clarification={"month": "2026-01", "previous_month": "2025-12"},
             account_id=str(accounts[1]), expected_version=3)
    assert r.status_code == 404
    r = send(client, path, headers[0], clarification={"month": "2026-01", "previous_month": "2025-12"},
             account_id=str(accounts[0]), expected_version=3)
    assert r.status_code == 200 and r.json()["version"] == 4, r.text
    # Role-level isolation and least privilege, even in a write transaction.
    with workspace_connection(ws[0], digests[1], write=True) as conn:
        assert conn.execute("SELECT count(*) FROM conversation.turns").fetchone()[0] == 0
        assert conn.execute("SELECT count(*) FROM conversation.conversations").fetchone()[0] == 1
        for stmt in ("UPDATE conversation.conversations SET user_id = user_id",
                     "DELETE FROM conversation.turns",
                     "UPDATE conversation.turns SET status = 'abstained'",
                     "UPDATE public.accounts SET account_name = 'bad'"):
            with pytest.raises(psycopg.errors.InsufficientPrivilege), conn.transaction():
                conn.execute(stmt)
        with pytest.raises(psycopg.errors.InsufficientPrivilege), conn.transaction():
            conn.execute("INSERT INTO conversation.conversations(workspace_id,user_id) VALUES (%s,%s)",
                         (ws[0], users[0]))
    with workspace_connection(ws[0], digests[0]) as conn:
        assert conn.execute("SHOW transaction_read_only").fetchone()[0] == "on"
    # Same-workspace user cannot access history even if they know the ID.
    with psycopg.connect(os.environ["DATABASE_URL"]) as admin:
        admin.execute("DELETE FROM identity.memberships WHERE user_id=%s AND workspace_id=%s",
                      (users[1],ws[0]))
    assert client.get(other, headers=headers[1]).status_code == 404


def test_concurrent_turns_and_atomic_rollback(tenants, monkeypatch):
    _, _, ws, headers, _, _, _ = tenants
    client = TestClient(app)
    path = create(client, f"/v1/workspaces/{ws[0]}/conversations", headers[0])
    barrier = Barrier(2)
    def model(system, data):
        barrier.wait(timeout=15)
        return {"action": "abstain", "calls": [], "reason": "unsupported_operation",
                "intent": None, "missing_fields": []}
    monkeypatch.setattr(query, "planner", model)
    def worker(i):
        with TestClient(app) as c:
            return send(c, path, headers[0], question=f"Tell me a joke {i}", expected_version=0)
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(worker, range(2)))
    assert sorted(r.status_code for r in results) == [200, 409]
    assert len(client.get(path + "/turns", headers=headers[0]).json()["items"]) == 1
    assert client.get(path, headers=headers[0]).json()["version"] == 1

    # Force an actual CHECK-constraint failure during INSERT; the preceding
    # version increment must roll back in the same transaction.
    monkeypatch.setattr(query, "ask", lambda *a, **k: {
        "request_id": str(uuid4()), "status": "invalid_status"})
    r = send(client, path, headers[0], question="A new question", expected_version=1)
    assert r.status_code == 503
    assert client.get(path, headers=headers[0]).json()["version"] == 1
    assert len(client.get(path + "/turns", headers=headers[0]).json()["items"]) == 1


def test_revocation_during_inference(tenants, monkeypatch):
    identity, _, ws, headers, _, _, _ = tenants
    client = TestClient(app)
    path = create(client, f"/v1/workspaces/{ws[0]}/conversations", headers[0])
    def revoke(system, data):
        assert identity.post("/v1/auth/logout", headers=headers[0]).status_code == 204
        return clarify()
    monkeypatch.setattr(query, "planner", revoke)
    r = send(client, path, headers[0], question="How much did I spend?", expected_version=0)
    assert r.status_code == 401
    with psycopg.connect(os.environ["DATABASE_URL"]) as admin:
        assert admin.execute("SELECT version FROM conversation.conversations WHERE conversation_id=%s",
                             (path.split("/")[-1],)).fetchone()[0] == 0
        assert admin.execute("SELECT count(*) FROM conversation.turns WHERE conversation_id=%s",
                             (path.split("/")[-1],)).fetchone()[0] == 0
