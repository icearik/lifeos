"""Real role + RLS + dbt + pgvector integration; deterministic model and embeddings."""
import os
from pathlib import Path
import subprocess

import psycopg
import pytest
from fastapi.testclient import TestClient

from apps.api.tests.test_workspace_db import tenants  # reuse real registration and synthetic fixture
from app import query_service as service
from app.query_main import app
from rag.core import PreparedQuery

pytestmark = pytest.mark.skipif(os.getenv("RUN_QUERY_DB_TESTS") != "1",
                                reason="requires disposable migrated DB and dbt CLI")


def test_query_api_isolation_with_real_marts_and_vectors(tenants, monkeypatch):
    identity, _, ws, headers, _, accounts, docs = tenants
    with psycopg.connect(os.environ["DATABASE_URL"]) as admin:
        for i, (account, doc) in enumerate(zip(accounts, docs)):
            # Two distinct owned tenants and the separate legacy namespace.
            admin.execute("UPDATE public.transactions SET amount=%s WHERE account_id=%s",
                          (-25 * (i + 1), account))
            admin.execute("""INSERT INTO public.transactions(account_id, source_name, source_transaction_id,
                        transaction_date, description, amount, currency, category, transaction_type)
                        VALUES (%s,'rls-test','previous','2025-12-01','Synthetic expense',-5,'USD','food','expense')""",
                          (account,))
            admin.execute("UPDATE public.rag_chunks SET content=%s WHERE document_id=%s",
                          (f"SYNTHETIC_TENANT_{i}_ONLY", doc))
    root = Path(__file__).resolve().parents[1]
    subprocess.run(["dbt", "build", "--project-dir", "dbt", "--profiles-dir", "dbt"],
                   cwd=root, check=True, timeout=300)

    planner_calls = []

    def model(system, data):
        planner_calls.append(data)
        assert set(data) == {"question", "available_months"}
        calls = [{"name": "documents", "args": {"question": "policy"}}]
        if "2026-01" in data["question"]:
            calls.insert(0, {"name": "cashflow", "args": {"month": "2026-01"}})
        return {"action": "execute", "calls": calls, "intent": None,
                "missing_fields": [], "reason": None}

    monkeypatch.setattr(service, "planner", model)
    monkeypatch.setattr(service, "prepare_document_query",
                        lambda _: PreparedQuery("[" + ",".join(["1"] + ["0"] * 383) + "]", "test"))
    client = TestClient(app)
    for i in range(2):
        other = 1 - i
        prefix = f"/v1/workspaces/{ws[i]}"
        body = {"question": "Income in 2026-01 and policy", "account_id": str(accounts[i])}
        r = client.post(prefix + "/assistant/ask", headers=headers[i], json=body)
        assert r.status_code == 200, r.text
        evidence = r.json()["evidence"]
        assert float(evidence[0]["result"]["rows"][0]["expenses"]) == 25 * (i + 1)
        assert [v["text"] for v in evidence[1]["result"]["rows"]] == [f"SYNTHETIC_TENANT_{i}_ONLY"]
        for forbidden in (f"SYNTHETIC_TENANT_{other}_ONLY", "SYNTHETIC_TENANT_2_ONLY"):
            assert forbidden not in r.text
        r = client.post(prefix + "/assistant/ask", headers=headers[i], json={"question": "Find my policy"})
        assert r.status_code == 200 and r.json()["citations"] == [1]
        assert [v["text"] for v in r.json()["evidence"][0]["result"]["rows"]] == [f"SYNTHETIC_TENANT_{i}_ONLY"]
        params = {"account_id": str(accounts[i]), "month": "2026-01"}
        r = client.get(prefix + "/analytics/cashflow", headers=headers[i], params=params)
        assert r.status_code == 200 and float(r.json()["rows"][0]["expenses"]) == 25 * (i + 1)
        r = client.get(prefix + "/analytics/spending", headers=headers[i], params=params)
        assert r.status_code == 200 and float(r.json()["rows"][0]["spending_total"]) == 25 * (i + 1)
        r = client.get(prefix + "/analytics/compare", headers=headers[i],
                       params={**params, "previous_month": "2025-12"})
        assert r.status_code == 200 and float(r.json()["net_change"]) == 5 - 25 * (i + 1)
        n = len(planner_calls)
        assert client.post(prefix + "/assistant/ask", headers=headers[other], json=body).status_code == 404
        for forbidden_account in (accounts[other], accounts[2]):
            assert client.post(prefix + "/assistant/ask", headers=headers[i],
                               json={**body, "account_id":str(forbidden_account)}).status_code == 404
            assert client.get(prefix + "/analytics/cashflow", headers=headers[i],
                              params={**params,"account_id":str(forbidden_account)}).status_code == 404
        assert len(planner_calls) == n

    # Revoke while the planner is running; nothing may be disclosed afterward.
    def revoke(system, data):
        assert identity.post("/v1/auth/logout", headers=headers[0]).status_code == 204
        return model(system, data)
    monkeypatch.setattr(service, "planner", revoke)
    r = client.post(f"/v1/workspaces/{ws[0]}/assistant/ask",
                    headers=headers[0], json={"question": "Find my policy"})
    assert r.status_code == 401
    assert "SYNTHETIC_TENANT" not in r.text

    # A privileged URL must be rejected before model inference.
    monkeypatch.setenv("TENANT_DATABASE_URL", os.environ["DATABASE_URL"])
    n = len(planner_calls)
    r = client.post(f"/v1/workspaces/{ws[1]}/assistant/ask",
                    headers=headers[1], json={"question": "Find my policy"})
    assert r.status_code == 503 and len(planner_calls) == n
