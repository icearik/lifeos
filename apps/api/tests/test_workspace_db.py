"""Actual PostgreSQL role/RLS tests. Use only a disposable synthetic database."""
import os
import subprocess
from pathlib import Path
from uuid import UUID, uuid4

import psycopg
import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.security import token_digest
from app.tenant import workspace_connection

pytestmark = pytest.mark.skipif(
    os.getenv("RUN_TENANT_DB_TESTS") != "1",
    reason="requires migrations 001-007, identity and tenant login",
)
VECTOR = "[" + ",".join(["1"] + ["0"] * 383) + "]"


@pytest.fixture
def tenants():
    client = TestClient(app)
    users, workspaces, headers, digests = [], [], [], []
    account_ids, doc_ids = [], []
    key = f"ci/{uuid4()}"
    try:
        for _ in range(2):
            body = {"email": f"{uuid4()}@example.com", "password": "synthetic-only-password"}
            response = client.post("/v1/auth/register", json=body)
            assert response.status_code == 201, response.text
            users.append(UUID(response.json()["user_id"]))
            workspaces.append(UUID(response.json()["workspace_id"]))
            response = client.post("/v1/auth/login", json=body)
            assert response.status_code == 200, response.text
            token = response.json()["access_token"]
            headers.append({"Authorization": f"Bearer {token}"})
            digests.append(token_digest(token))

        with psycopg.connect(os.environ["DATABASE_URL"]) as admin:
            for ws in [*workspaces, None]:
                account = admin.execute("""
                    INSERT INTO public.accounts(account_name,account_type,workspace_id)
                    VALUES ('RLS synthetic','checking',%s) RETURNING account_id
                    """, (ws,)).fetchone()[0]
                account_ids.append(account)
                admin.execute("""
                    INSERT INTO public.transactions(account_id,source_name,source_transaction_id,
                        transaction_date,description,amount,currency,category,transaction_type)
                    VALUES (%s,'rls-test','same-id','2026-01-02','Synthetic expense',-25,'USD','food','expense')
                    """, (account,))
                doc = admin.execute("""
                    INSERT INTO public.rag_documents(workspace_id,source_key,content_hash,title)
                    VALUES (%s,%s,'synthetic','Synthetic doc') RETURNING document_id
                    """, (ws, key)).fetchone()[0]
                doc_ids.append(doc)
                admin.execute("""
                    INSERT INTO public.rag_chunks(document_id,ordinal,content,embedding,embedding_model)
                    VALUES (%s,0,'synthetic content',%s::vector,'test')
                    """, (doc, VECTOR))
        yield client, users, workspaces, headers, digests, account_ids, doc_ids
    finally:
        # Delete only our synthetic fixtures. Marts may have been built during the test.
        with psycopg.connect(os.environ["DATABASE_URL"]) as admin:
            for table in ("analytics.mart_monthly_cashflow", "analytics.mart_spending_by_category",
                          "analytics.fct_transactions", "analytics.dim_accounts"):
                if admin.execute("SELECT to_regclass(%s)", (table,)).fetchone()[0]:
                    from psycopg import sql
                    admin.execute(sql.SQL("DELETE FROM {} WHERE account_id = ANY(%s::uuid[])").format(
                        sql.Identifier(*table.split("."))), (account_ids,))
            admin.execute("DELETE FROM public.rag_documents WHERE document_id=ANY(%s::uuid[])", (doc_ids,))
            admin.execute("DELETE FROM public.transactions WHERE account_id=ANY(%s::uuid[])", (account_ids,))
            admin.execute("DELETE FROM public.accounts WHERE account_id=ANY(%s::uuid[])", (account_ids,))
            admin.execute("DELETE FROM identity.users WHERE user_id=ANY(%s::uuid[])", (users,))
            admin.execute("DELETE FROM identity.workspaces WHERE workspace_id=ANY(%s::uuid[])", (workspaces,))


def ids(conn, table, column):
    # All table/column strings below are static test constants.
    return {row[0] for row in conn.execute(f"SELECT {column} FROM {table}")}


def set_context(conn, workspace, digest):
    conn.execute("SELECT set_config('lifeos.workspace_id',%s,true)", (str(workspace),))
    conn.execute("SELECT set_config('lifeos.session_digest',%s,true)", (digest,))


def test_http_and_direct_rls(tenants):
    client, _, ws, headers, digests, accounts, docs = tenants
    for i in range(2):
        j = 1 - i
        base = f"/v1/workspaces/{ws[i]}"
        for kind, id_field, expected in (
            ("accounts", "account_id", accounts[i]), ("documents", "document_id", docs[i])
        ):
            response = client.get(f"{base}/{kind}", headers=headers[i])
            assert response.status_code == 200, response.text
            assert {r[id_field] for r in response.json()} == {str(expected)}
            assert response.headers["Cache-Control"] == "no-store"
            assert client.get(f"{base}/{kind}", headers=headers[j]).status_code == 404
            assert client.get(f"{base}/{kind}").status_code == 401
            assert client.get(f"{base}/{kind}", headers={"Authorization": "Bearer fake"}).status_code == 401
            assert client.get(f"/v1/workspaces/{uuid4()}/{kind}", headers=headers[i]).status_code == 404
        with workspace_connection(ws[i], digests[i]) as conn:
            # Deliberately omit WHERE workspace_id altogether.
            assert ids(conn, "public.accounts", "account_id") == {accounts[i]}
            assert ids(conn, "public.transactions", "account_id") == {accounts[i]}
            assert ids(conn, "public.rag_documents", "document_id") == {docs[i]}
            assert ids(conn, "public.rag_chunks", "document_id") == {docs[i]}
            assert conn.execute("SELECT count(*) FROM transactions WHERE account_id=%s", (accounts[j],)).fetchone()[0] == 0


def test_fail_closed_context_and_privileges(tenants):
    _, _, ws, _, digests, accounts, _ = tenants
    with psycopg.connect(os.environ["TENANT_DATABASE_URL"]) as conn:
        with conn.transaction():
            assert conn.execute("SELECT current_user,session_user").fetchone() == ("lifeos_tenant", "lifeos_tenant")
            assert ids(conn, "public.accounts", "account_id") == set()
            set_context(conn, ws[0], "forged")
            assert ids(conn, "public.rag_chunks", "document_id") == set()
            set_context(conn, ws[1], digests[0])
            assert ids(conn, "public.transactions", "account_id") == set()
            set_context(conn, "malformed", digests[0])
            assert ids(conn, "public.accounts", "account_id") == set()
            set_context(conn, ws[0], digests[0])
            assert ids(conn, "public.accounts", "account_id") == {accounts[0]}
        with conn.transaction():
            # Same physical connection, new transaction: local GUCs must not persist.
            assert ids(conn, "public.accounts", "account_id") == set()
            for table in ("identity.users", "identity.sessions", "identity.memberships",
                          "public.raw_transactions", "public.ingestion_runs"):
                with pytest.raises(psycopg.errors.InsufficientPrivilege), conn.transaction():
                    conn.execute(f"SELECT * FROM {table} LIMIT 1")
            with pytest.raises(psycopg.errors.InsufficientPrivilege), conn.transaction():
                conn.execute("SET ROLE lifeos")
        with conn.transaction():
            conn.execute("SET TRANSACTION READ WRITE")
            set_context(conn, ws[0], digests[0])
            for query in ("DELETE FROM public.accounts", "UPDATE public.rag_documents SET title='changed'",
                          "INSERT INTO public.accounts(account_name,account_type) VALUES ('forbidden','cash')"):
                with pytest.raises(psycopg.errors.InsufficientPrivilege), conn.transaction():
                    conn.execute(query)
            assert not conn.execute("SELECT has_schema_privilege(current_user,'public','CREATE')").fetchone()[0]
            assert not conn.execute("SELECT rolbypassrls OR rolsuper FROM pg_roles WHERE rolname=current_user").fetchone()[0]


def test_privileged_url_is_rejected(tenants, monkeypatch):
    client, _, ws, headers, _, _, _ = tenants
    monkeypatch.setenv("TENANT_DATABASE_URL", os.environ["DATABASE_URL"])
    response = client.get(f"/v1/workspaces/{ws[0]}/accounts", headers=headers[0])
    assert response.status_code == 503
    assert response.json()["detail"] == "Incorrect workspace database role"


def test_revocation_and_expiry(tenants):
    client, users, ws, headers, digests, _, _ = tenants
    with psycopg.connect(os.environ["TENANT_DATABASE_URL"]) as conn:
        set_context(conn, ws[0], digests[0])
        assert ids(conn, "public.accounts", "account_id")
        # READ COMMITTED: a new statement re-checks membership and session, even
        # if the existing connection originally authenticated successfully.
        with psycopg.connect(os.environ["DATABASE_URL"]) as admin:
            admin.execute("DELETE FROM identity.memberships WHERE user_id=%s AND workspace_id=%s", (users[0], ws[0]))
        assert ids(conn, "public.accounts", "account_id") == set()
        with psycopg.connect(os.environ["DATABASE_URL"]) as admin:
            admin.execute("INSERT INTO identity.memberships VALUES (%s,%s,'member')", (users[0], ws[0]))
        assert ids(conn, "public.accounts", "account_id")
        assert client.post("/v1/auth/logout", headers=headers[0]).status_code == 204
        assert ids(conn, "public.rag_documents", "document_id") == set()
    with psycopg.connect(os.environ["DATABASE_URL"]) as admin:
        admin.execute("UPDATE identity.sessions SET expires_at=now()-interval '1 second' WHERE user_id=%s", (users[1],))
    assert client.get(f"/v1/workspaces/{ws[1]}/accounts", headers=headers[1]).status_code == 401


def test_legacy_role_excludes_assigned_data(tenants):
    _, _, _, _, _, _, docs = tenants
    with psycopg.connect(os.environ["DATABASE_URL"]) as conn:
        conn.execute("SET ROLE lifeos_assistant")
        # Only test our fixture IDs, since older ingestion tests may leave rows.
        assert ids(conn, "public.rag_documents", "document_id") & set(docs) == {docs[2]}
        assert ids(conn, "public.rag_chunks", "document_id") & set(docs) == {docs[2]}


@pytest.mark.skipif(os.getenv("RUN_TENANT_DBT_TESTS") != "1",
                    reason="requires dbt CLI and repository-root access")
def test_mart_isolation_survives_dbt_rebuild(tenants):
    _, _, ws, _, digests, accounts, _ = tenants
    root = Path(__file__).resolve().parents[3]
    marts = ("analytics.mart_monthly_cashflow", "analytics.mart_spending_by_category")
    for _ in range(2):
        subprocess.run(["dbt", "build", "--project-dir", "dbt", "--profiles-dir", "dbt"],
                       cwd=root, check=True, timeout=300)
        for i in range(2):
            with workspace_connection(ws[i], digests[i]) as conn:
                for mart in marts:
                    assert ids(conn, mart, "account_id") == {accounts[i]}
        with psycopg.connect(os.environ["TENANT_DATABASE_URL"]) as conn:
            for mart in marts:
                assert ids(conn, mart, "account_id") == set()
        with psycopg.connect(os.environ["DATABASE_URL"]) as conn:
            conn.execute("SET ROLE lifeos_assistant")
            for mart in marts:
                assert ids(conn, mart, "account_id") & set(accounts) == {accounts[2]}
