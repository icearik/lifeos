"""Small protected read endpoints; ingestion and assistant integration are separate."""
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response
from psycopg.rows import dict_row

from .identity import credential
from .tenant import workspace_connection

router = APIRouter(prefix="/v1/workspaces", tags=["workspaces"])


@router.get("/{workspace_id}/accounts")
def list_accounts(workspace_id: UUID, response: Response,
                  digest: str = Depends(credential),
                  limit: int = Query(100, ge=1, le=100),
                  offset: int = Query(0, ge=0, le=100000)):
    response.headers["Cache-Control"] = "no-store"
    with workspace_connection(workspace_id, digest) as conn:
        with conn.cursor(row_factory=dict_row) as cur:
            # Intentionally no WHERE workspace_id: RLS is the data boundary.
            return cur.execute("""
                SELECT account_id, account_name, account_type, currency, created_at
                FROM public.accounts ORDER BY account_id LIMIT %s OFFSET %s
                """, (limit, offset)).fetchall()


@router.get("/{workspace_id}/documents")
def list_documents(workspace_id: UUID, response: Response,
                   digest: str = Depends(credential),
                   limit: int = Query(100, ge=1, le=100),
                   offset: int = Query(0, ge=0, le=100000)):
    response.headers["Cache-Control"] = "no-store"
    with workspace_connection(workspace_id, digest) as conn:
        with conn.cursor(row_factory=dict_row) as cur:
            return cur.execute("""
                SELECT document_id, source_key, title, updated_at
                FROM public.rag_documents ORDER BY document_id LIMIT %s OFFSET %s
                """, (limit, offset)).fetchall()
