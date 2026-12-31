"""No database required; fail closed before accessing any privileged URL."""
from uuid import uuid4

from fastapi.testclient import TestClient
from app.main import app
from app.tenant import workspace_connection
from fastapi import HTTPException
import pytest


def test_workspace_missing_bearer():
    client = TestClient(app)
    assert client.get(f"/v1/workspaces/{uuid4()}/accounts").status_code == 401


def test_workspace_missing_url_never_falls_back(monkeypatch):
    monkeypatch.delenv("TENANT_DATABASE_URL", raising=False)
    monkeypatch.setenv("DATABASE_URL", "postgresql://not-used")
    with pytest.raises(HTTPException) as error:
        with workspace_connection(uuid4(), "digest"):
            pytest.fail("Should never connect")
    assert error.value.status_code == 503


def test_workspace_pagination_validation():
    client = TestClient(app)
    assert client.get(f"/v1/workspaces/{uuid4()}/documents?limit=101",
                      headers={"Authorization": "Bearer fake"}).status_code == 422
