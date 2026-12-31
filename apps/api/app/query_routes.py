"""Stable JSON HTTP contracts for the isolated query API."""
from typing import Annotated, Any, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, ConfigDict, StringConstraints

from .auth import credential
from . import query_service

router = APIRouter(prefix="/v1/workspaces/{workspace_id}", tags=["queries"])
Month = Annotated[str, Query(pattern=r"^[0-9]{4}-(?:0[1-9]|1[0-2])$")]
Digest = Annotated[str, Depends(credential)]
Question = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000, strict=True)]


class AskRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    question: Question
    account_id: UUID | None = None


class Evidence(BaseModel):
    id: int
    tool: Literal["cashflow", "spending", "compare", "documents"]
    result: dict[str, Any]


class AskResponse(BaseModel):
    request_id: UUID
    status: Literal["evidence_rendered", "clarification_required", "abstained"]
    answer: str
    citations: list[int]
    evidence: list[Evidence]
    decision: dict[str, Any] | None = None


@router.post("/assistant/ask", response_model=AskResponse, response_model_exclude_none=True)
def ask(workspace_id: UUID, body: AskRequest, digest: Digest):
    return query_service.ask(workspace_id, digest, body.question, body.account_id)


@router.get("/analytics/cashflow")
def cashflow(workspace_id: UUID, account_id: UUID, month: Month, digest: Digest):
    return query_service.analytics("cashflow", workspace_id, digest, account_id, month)


@router.get("/analytics/spending")
def spending(workspace_id: UUID, account_id: UUID, month: Month, digest: Digest):
    return query_service.analytics("spending", workspace_id, digest, account_id, month)


@router.get("/analytics/compare")
def compare(workspace_id: UUID, account_id: UUID, month: Month,
            previous_month: Month, digest: Digest):
    return query_service.analytics("compare", workspace_id, digest, account_id, month, previous_month)
