"""Authenticated, read-only query orchestration. Never imports the admin API."""
import math
import os
from threading import Lock
from urllib.parse import urlparse
from uuid import UUID

from fastapi import HTTPException

from assistant_tools.agent import Failure, model_call, run
from assistant_tools.tools import execute, validate
from rag.core import LocalEmbedder, prepare_query
from .tenant import workspace_connection

_LOCAL_PLANNER_HOSTS = {"localhost", "127.0.0.1", "host.docker.internal", "llm"}
_embedder = None
_embedder_lock = Lock()


def planner(system, data):
    """Only the question and date context reach the configured planner.

    Remote HTTPS inference requires explicit operator opt-in. No credentials,
    tenant IDs, account IDs, database rows or retrieved evidence are added to it.
    """
    endpoint = os.getenv("LIFEOS_LLM_ENDPOINT", "")
    try:
        target = urlparse(endpoint)
        timeout = float(os.getenv("LIFEOS_QUERY_LLM_TIMEOUT", "20"))
        if not math.isfinite(timeout) or not 1 <= timeout <= 30:
            raise ValueError()
        if not target.hostname or target.username or target.password:
            raise ValueError()
        if target.hostname not in _LOCAL_PLANNER_HOSTS:
            if target.scheme != "https" or os.getenv("LIFEOS_ALLOW_REMOTE_PLANNER") != "true":
                raise ValueError()
        elif target.scheme not in ("http", "https"):
            raise ValueError()
    except (ValueError, TypeError):
        raise Failure("invalid_configuration") from None
    return model_call(system, data, timeout=timeout)


def prepare_document_query(question):
    """One lazy CPU model per worker; serialize initialization and encode."""
    global _embedder
    with _embedder_lock:
        if _embedder is None:
            _embedder = LocalEmbedder()
        return prepare_query(question, _embedder)


def require_account(conn, workspace_id: UUID, account_id: UUID):
    row = conn.execute(
        """SELECT currency FROM public.accounts
           WHERE workspace_id = %s AND account_id = %s""",
        (workspace_id, account_id),
    ).fetchone()
    if row is None:
        raise HTTPException(404, "Account not found")
    if row[0] != "USD":
        raise HTTPException(422, "Only USD accounts are supported")


def authorize(workspace_id: UUID, digest: str, account_id: UUID | None):
    with workspace_connection(workspace_id, digest) as conn:
        if account_id is not None:
            require_account(conn, workspace_id, account_id)


def scoped_tool(name, args, *, workspace_id: UUID, digest: str,
                account_id: UUID | None):
    """Revalidate tool inputs and scope before executing fixed SQL."""
    validate(name, args)
    if name != "documents":
        if account_id is None or UUID(args["account_id"]) != account_id:
            raise Failure("invalid_plan")
    # The potentially slow local embedding runs outside the SQL transaction.
    # Preflight authorization precedes inference; the tool checks it again below.
    prepared = prepare_document_query(args["question"]) if name == "documents" else None
    with workspace_connection(workspace_id, digest) as conn:
        if name != "documents":
            require_account(conn, workspace_id, account_id)
        return execute(name, args, conn, None,
                       workspace_id=workspace_id, prepared_query=prepared)


def ask(workspace_id: UUID, digest: str, question: str, account_id: UUID | None, *, plan_guard=None):
    # Never call the LLM on behalf of an unauthorized workspace or account.
    authorize(workspace_id, digest, account_id)

    def dispatch(name, args):
        return scoped_tool(name, args, workspace_id=workspace_id,
                           digest=digest, account_id=account_id)

    result = run(question, str(account_id) if account_id is not None else None,
                 dispatch, call=planner, actions=True, allow_missing_account=True, plan_guard=plan_guard)
    # Recheck after inference, including abstentions / clarification / failures.
    # A revoked session or ownership change must not return cached evidence.
    authorize(workspace_id, digest, account_id)
    if result["status"] == "failed":
        code = result.get("error", {}).get("code")
        if code == "account_required":
            raise HTTPException(422, {"code": "account_required", "message": "Select an account for financial questions."})
        if code in ("invalid_model_output", "invalid_plan"):
            raise HTTPException(502, {"code": "invalid_plan", "message": "The planner returned an invalid response."})
        if code in ("model_unavailable", "invalid_configuration"):
            raise HTTPException(503, {"code": "planner_unavailable", "message": "The planner is unavailable."})
        raise HTTPException(503, {"code": "query_unavailable", "message": "Unable to complete the query safely."})
    return result


def analytics(name: str, workspace_id: UUID, digest: str, account_id: UUID,
              month: str, previous_month: str | None = None):
    # Deterministic analytics don't invoke the planner or embedding model.
    args = {"account_id": str(account_id), "currency": "USD", "month": month}
    if name == "compare":
        args["previous_month"] = previous_month
    try:
        validate(name, args)
        if name == "compare" and month == previous_month:
            raise ValueError()
    except (ValueError, TypeError, AttributeError):
        raise HTTPException(422, "Use valid, distinct YYYY-MM months") from None
    with workspace_connection(workspace_id, digest) as conn:
        require_account(conn, workspace_id, account_id)
        result = execute(name, args, conn, None, workspace_id=workspace_id)
    # No long running model here, but repeat the same authorization check
    # before releasing financial evidence.
    authorize(workspace_id, digest, account_id)
    return result
