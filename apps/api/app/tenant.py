"""Request-scoped, read-only-by-default PostgreSQL access for authenticated workspaces."""
import os
from contextlib import contextmanager
from uuid import UUID

import psycopg
from fastapi import HTTPException


@contextmanager
def workspace_connection(workspace_id: UUID, digest: str, *, write: bool = False):
    """Yield a tuple-row connection; never fall back to DATABASE_URL.

    PostgreSQL validates the session and membership for each statement via RLS.
    A new connection per request avoids context leakage across users. If pooling
    is introduced, preserve the transaction boundary and local-only settings.
    """
    url = os.getenv("TENANT_DATABASE_URL")
    if not url:
        raise HTTPException(503, "Workspace service not configured")
    try:
        with psycopg.connect(url, connect_timeout=5) as conn:
            conn.execute("SET TRANSACTION READ WRITE" if write else "SET TRANSACTION READ ONLY")
            if conn.execute("SELECT current_user, session_user").fetchone() != (
                "lifeos_tenant", "lifeos_tenant"
            ):
                raise HTTPException(503, "Incorrect workspace database role")
            conn.execute("SET LOCAL statement_timeout = '5s'")
            # set_config supports bind parameters, unlike SET LOCAL name = %s.
            conn.execute("SELECT set_config('lifeos.session_digest', %s, true)", (digest,))
            conn.execute("SELECT set_config('lifeos.workspace_id', %s, true)", (str(workspace_id),))
            user_id, active_id = conn.execute(
                "SELECT identity.session_user_id(), identity.active_workspace()"
            ).fetchone()
            if user_id is None:
                raise HTTPException(401, "Invalid session", headers={"WWW-Authenticate": "Bearer"})
            if active_id is None:
                # Do not distinguish unknown workspaces from other users' workspaces.
                raise HTTPException(404, "Workspace not found")
            yield conn
    except psycopg.Error:
        # Never expose SQL errors, connection strings or credentials to clients.
        raise HTTPException(503, "Workspace database unavailable") from None
