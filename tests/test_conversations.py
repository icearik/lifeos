"""No-network request contracts and clarification plan safety."""
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app import conversation_service as service
from app.query_main import app
from assistant_tools.agent import Failure, run


@pytest.mark.parametrize("changes", [
    {"question": " "},
    {"question": "x" * 1801},
    {"question": 42},
    {"question": "hello", "clarification": {"month": "2026-01"}},
    {"question": None},
    {"question": None, "clarification": {"month": "2026-13"}},
    {"question": None, "clarification": {"month": "0000-01"}},
    {"question": None, "clarification": {"month": "2026-01", "previous_month": "2026-01"}},
    {"question": None, "clarification": {"month": "2026-01", "account_id": str(uuid4())}},
    {"question": None, "clarification": {"previous_month": "2026-01"}},
    {"expected_version": -1},
    {"expected_version": "1"},
    {"expected_version": True},
    {"client_turn_id": "bad"},
    {"user_id": str(uuid4())},
])
def test_invalid_turns_do_not_reach_service(monkeypatch, changes):
    def fail(*args):
        pytest.fail("Invalid request reached service")
    monkeypatch.setattr(service, "turn", fail)
    body = {"question": "How much did I spend?", "client_turn_id": str(uuid4()),
            "expected_version": 0, **changes}
    r = TestClient(app).post(f"/v1/workspaces/{uuid4()}/conversations/{uuid4()}/turns",
                             headers={"Authorization": "Bearer test"}, json=body)
    assert r.status_code == 422


def test_auth_and_pagination_validation():
    base = f"/v1/workspaces/{uuid4()}/conversations"
    client = TestClient(app)
    assert client.post(base).status_code == 401
    assert client.get(base, headers={"Authorization": "Bearer test"},
                      params={"limit": 101}).status_code == 422
    assert client.get(f"{base}/{uuid4()}/turns", headers={"Authorization": "Bearer test"},
                      params={"after": -1}).status_code == 422


def test_guard_before_dispatch():
    question = "Compare 2026-01 and 2025-12"
    slots = {"month": "2026-01", "previous_month": "2025-12"}
    guard = service.require_clarification("compare", slots)

    def model(system, data):
        return {"action": "execute", "calls": [
            {"name": "documents", "args": {"question": "policy"}},
            {"name": "compare", "args": {"month": slots["previous_month"],
                                         "previous_month": slots["month"]}}
        ], "intent": None, "missing_fields": [], "reason": None}
    dispatched = []
    result = run(question, str(uuid4()), lambda *args: dispatched.append(args),
                 actions=True, call=model, plan_guard=guard)
    assert result["status"] == "failed"
    assert result["error"]["code"] == "invalid_plan"
    assert dispatched == []
    with pytest.raises(Failure):
        guard([{"name": "cashflow", "args": slots}])
    guard([{"name": "compare", "args": slots},
           {"name": "documents", "args": {"question": "policy"}}])
