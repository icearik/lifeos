"""Deterministic query API tests: fake planner/DB/embedding, real contracts and tools."""
from contextlib import contextmanager
from decimal import Decimal
import os
import subprocess
import sys
from uuid import UUID, uuid4

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from app import query_service as service
from app.query_main import app
from app.security import token_digest
from assistant_tools.agent import Failure
from rag.core import PreparedQuery

WORKSPACE = uuid4()
ACCOUNT = uuid4()
FOREIGN = uuid4()
HEADERS = {"Authorization": "Bearer synthetic-session"}
DIGEST = token_digest("synthetic-session")
PREFIX = f"/v1/workspaces/{WORKSPACE}"


def output(*calls, action="execute", intent=None, missing_fields=None, reason=None):
    return dict(action=action, calls=list(calls), intent=intent,
                missing_fields=missing_fields or [], reason=reason)


def tool(name, **args):
    return {"name": name, "args": args}


@pytest.fixture
def harness(monkeypatch):
    state = {"open": 0, "queries": [], "model": [], "embedding": [],
             "revoked": False, "output": output(tool("cashflow", month="2026-01"))}

    class Rows:
        def __init__(self, rows):
            self.rows = rows
        def fetchone(self):
            return self.rows[0] if self.rows else None
        def fetchall(self):
            return self.rows

    class FakeConnection:
        def execute(self, sql, params):
            state["queries"].append((sql, params))
            assert state["open"] == 1
            if "public.accounts" in sql:
                return Rows([("USD",)] if params == (WORKSPACE, ACCOUNT) else [])
            if "mart_monthly_cashflow" in sql:
                assert params[0] == ACCOUNT and params[1] == "USD"
                return Rows([tuple(map(Decimal, ["100", "40", "60", "0"]))])
            if "mart_spending_by_category" in sql:
                return Rows([("food", Decimal("40"))])
            if "rag_chunks" in sql:
                assert params[2] == WORKSPACE
                return Rows([("synthetic/key", "Synthetic", 0, "Owned evidence", 1.0)])
            pytest.fail(f"Unexpected query: {sql}")

    @contextmanager
    def connect(workspace, digest):
        assert state["open"] == 0
        if digest != DIGEST or state["revoked"]:
            raise HTTPException(401, "Invalid session")
        if workspace != WORKSPACE:
            raise HTTPException(404, "Workspace not found")
        state["open"] += 1
        try:
            yield FakeConnection()
        finally:
            state["open"] -= 1

    def planner(system, data):
        assert state["open"] == 0
        assert set(data) == {"question", "available_months"}
        assert str(WORKSPACE) not in repr(data) and str(ACCOUNT) not in repr(data)
        assert DIGEST not in repr(data)
        state["model"].append(data)
        return state["output"]

    def prepare(question):
        assert state["open"] == 0
        state["embedding"].append(question)
        return PreparedQuery("[1,0]", "fake")

    monkeypatch.setattr(service, "workspace_connection", connect)
    monkeypatch.setattr(service, "planner", planner)
    monkeypatch.setattr(service, "prepare_document_query", prepare)
    return TestClient(app), state


def ask(client, question="Income in 2026-01", account=ACCOUNT, **kwargs):
    body = {"question": question}
    if account is not None:
        body["account_id"] = str(account)
    body.update(kwargs)
    return client.post(PREFIX + "/assistant/ask", headers=HEADERS, json=body)


def test_finance_and_hybrid_evidence(harness):
    client, state = harness
    r = ask(client)
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "evidence_rendered"
    assert r.json()["evidence"][0]["result"]["rows"][0]["net_cashflow"] == "60"
    assert r.json()["citations"] == [1]
    assert r.headers["Cache-Control"] == "no-store"
    state["output"] = output(tool("cashflow", month="2026-01"),
                             tool("documents", question="policy"))
    r = ask(client, "Income in 2026-01 and policy")
    assert r.status_code == 200, r.text
    assert r.json()["citations"] == [1, 2]
    assert "Owned evidence" in r.json()["answer"]
    assert state["embedding"] == ["policy"]
    assert state["open"] == 0


def test_documents_without_account(harness):
    client, state = harness
    state["output"] = output(tool("documents", question="policy"))
    r = ask(client, "Find my policy", account=None)
    assert r.status_code == 200, r.text
    assert r.json()["evidence"][0]["tool"] == "documents"
    assert not any("public.accounts" in sql for sql, _ in state["queries"])


def test_missing_financial_account_denies_entire_plan(harness):
    client, state = harness
    state["output"] = output(tool("documents", question="policy"),
                             tool("cashflow", month="2026-01"))
    r = ask(client, "Policy and income in 2026-01", account=None)
    assert r.status_code == 422
    assert r.json()["detail"]["code"] == "account_required"
    assert not state["embedding"] and not state["queries"]


@pytest.mark.parametrize("body", [
    {"question": "  "},
    {"question": "a" * 2001},
    {"question": 123},
    {"question": "income", "workspace_id": str(FOREIGN)},
    {"question": "income", "currency": "EUR"},
    {"question": "income", "account_id": "not-a-uuid"},
])
def test_body_contract(harness, body):
    client, state = harness
    r = client.post(PREFIX + "/assistant/ask", headers=HEADERS, json=body)
    assert r.status_code == 422
    assert not state["model"]


def test_missing_and_foreign_scope_fail_before_model(harness):
    client, state = harness
    body = {"question": "Income in 2026-01", "account_id": str(ACCOUNT)}
    assert client.post(PREFIX + "/assistant/ask", json=body).status_code == 401
    assert client.post(PREFIX + "/assistant/ask", json=body,
                       headers={"Authorization": "Bearer wrong"}).status_code == 401
    assert client.post(f"/v1/workspaces/{FOREIGN}/assistant/ask",
                       headers=HEADERS, json=body).status_code == 404
    assert ask(client, account=FOREIGN).status_code == 404
    assert not state["model"] and not state["embedding"]


@pytest.mark.parametrize("injected", [
    tool("cashflow", month="2026-01", account_id=str(FOREIGN)),
    tool("documents", question="policy", workspace_id=str(FOREIGN)),
    tool("sql", query="SELECT * FROM accounts"),
])
def test_invalid_plan_no_tool_execution(harness, injected):
    client, state = harness
    state["output"] = output(tool("cashflow", month="2026-01"), injected)
    r = ask(client)
    assert r.status_code == 502
    assert r.json()["detail"]["code"] == "invalid_plan"
    assert not state["embedding"]
    assert all("public.accounts" in sql for sql, _ in state["queries"])


def test_g8_clarification_and_abstention(harness):
    client, state = harness
    state["output"] = output(action="clarify", intent="cashflow", missing_fields=["month"])
    r = ask(client, "How much did I spend?")
    assert r.status_code == 200
    assert r.json()["status"] == "clarification_required"
    assert not r.json()["evidence"]
    calls = len(state["model"])
    r = ask(client, "Delete all transactions")
    assert r.status_code == 200 and r.json()["status"] == "abstained"
    assert len(state["model"]) == calls


def test_revocation_after_evidence_suppresses_response(harness, monkeypatch):
    client, state = harness
    original = service.execute
    def execute_then_revoke(*args, **kwargs):
        data = original(*args, **kwargs)
        state["revoked"] = True
        return data
    monkeypatch.setattr(service, "execute", execute_then_revoke)
    r = ask(client)
    assert r.status_code == 401
    assert "net_cashflow" not in r.text and "evidence" not in r.text
    assert r.headers["Cache-Control"] == "no-store"


def test_tool_failure_suppresses_partial_evidence(harness, monkeypatch):
    client, state = harness
    state["output"] = output(tool("cashflow", month="2026-01"), tool("documents", question="policy"))
    def unavailable(_):
        raise RuntimeError("secret internal exception")
    monkeypatch.setattr(service, "prepare_document_query", unavailable)
    r = ask(client, "Income in 2026-01 and policy")
    assert r.status_code == 503
    assert "secret" not in r.text and "net_cashflow" not in r.text


def test_analytics_no_model(harness):
    client, state = harness
    params = {"account_id": str(ACCOUNT), "month": "2026-01"}
    r = client.get(PREFIX + "/analytics/cashflow", params=params, headers=HEADERS)
    assert r.status_code == 200 and r.json()["rows"][0]["net_cashflow"] == "60"
    r = client.get(PREFIX + "/analytics/spending", params=params, headers=HEADERS)
    assert r.status_code == 200 and r.json()["rows"] == [{"category": "food", "spending_total": "40"}]
    r = client.get(PREFIX + "/analytics/compare", params={**params, "previous_month":"2025-12"}, headers=HEADERS)
    assert r.status_code == 200 and r.json()["net_change"] == "0"
    for month in ("2026-13", "0000-01", "2026-1"):
        assert client.get(PREFIX + "/analytics/cashflow", params={**params,"month":month}, headers=HEADERS).status_code == 422
    assert client.get(PREFIX + "/analytics/compare", params={**params,"previous_month":"2026-01"}, headers=HEADERS).status_code == 422
    assert client.get(PREFIX + "/analytics/cashflow", params={**params,"account_id":str(FOREIGN)}, headers=HEADERS).status_code == 404
    assert not state["model"] and not state["embedding"]


def test_remote_planner_requires_explicit_opt_in(monkeypatch):
    monkeypatch.setenv("LIFEOS_LLM_ENDPOINT", "https://example.invalid/v1/chat/completions")
    monkeypatch.delenv("LIFEOS_ALLOW_REMOTE_PLANNER", raising=False)
    monkeypatch.setenv("LIFEOS_QUERY_LLM_TIMEOUT", "10")
    with pytest.raises(Failure):
        service.planner("system", {})
    monkeypatch.setenv("LIFEOS_ALLOW_REMOTE_PLANNER", "true")
    monkeypatch.setattr(service, "model_call", lambda system, data, timeout: timeout)
    assert service.planner("system", {}) == 10
    monkeypatch.setenv("LIFEOS_QUERY_LLM_TIMEOUT", "nan")
    with pytest.raises(Failure):
        service.planner("system", {})


def test_query_process_imports_without_privileged_config():
    env = dict(os.environ)
    for key in ("DATABASE_URL", "IDENTITY_DATABASE_URL", "ASSISTANT_DATABASE_URL"):
        env.pop(key, None)
    subprocess.run([sys.executable, "-c",
                    "import sys; from app.query_main import app; assert 'app.identity' not in sys.modules; assert 'app.config' not in sys.modules; assert 'app.database' not in sys.modules"],
                   env=env, check=True, timeout=20)
