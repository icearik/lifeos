"""Versioned conversations; the stateless query routes remain unchanged."""
from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Query
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from . import conversation_service as service
from .query_routes import AskResponse, Digest

router = APIRouter(prefix="/v1/workspaces/{workspace_id}/conversations",
                   tags=["conversations"])
Month = Annotated[str, StringConstraints(strict=True, pattern=r"^[0-9]{4}-(?:0[1-9]|1[0-2])$")]
Question = Annotated[str, StringConstraints(strict=True, strip_whitespace=True,
                                             min_length=1, max_length=1800)]
Limit = Annotated[int, Query(ge=1, le=100)]


class Clarification(BaseModel):
    model_config = ConfigDict(extra="forbid")
    month: Month
    previous_month: Month | None = None

    @model_validator(mode="after")
    def dates(self):
        if self.month.startswith("0000") or (
            self.previous_month is not None and
            (self.previous_month.startswith("0000") or self.previous_month == self.month)
        ):
            raise ValueError("Use valid, distinct calendar months")
        return self


class TurnRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    client_turn_id: UUID
    expected_version: Annotated[int, Field(strict=True, ge=0, le=2147483647)]
    question: Question | None = None
    clarification: Clarification | None = None
    account_id: UUID | None = None

    @model_validator(mode="after")
    def one_mode(self):
        if (self.question is None) == (self.clarification is None):
            raise ValueError("Provide exactly one of question or clarification")
        return self


class Pending(BaseModel):
    intent: Literal["cashflow", "spending", "compare"]
    fields: list[Literal["month", "previous_month"]]


class Conversation(BaseModel):
    conversation_id: UUID
    version: int
    created_at: datetime
    updated_at: datetime
    pending: Pending | None


class ConversationPage(BaseModel):
    items: list[Conversation]
    next_before: UUID | None


class TurnSummary(BaseModel):
    turn_index: int
    client_turn_id: UUID
    request_id: UUID
    original_question: str
    account_id: UUID | None
    clarification: Clarification | None
    status: Literal["clarification_required", "evidence_rendered", "abstained"]
    pending: Pending | None
    created_at: datetime


class HistoryPage(BaseModel):
    items: list[TurnSummary]
    next_after: int | None


class TurnResponse(BaseModel):
    conversation_id: UUID
    version: int
    client_turn_id: UUID
    pending: Pending | None
    response: AskResponse


@router.post("", response_model=Conversation, status_code=201)
def create(workspace_id: UUID, digest: Digest):
    return service.create(workspace_id, digest)


@router.get("", response_model=ConversationPage)
def list_conversations(workspace_id: UUID, digest: Digest, limit: Limit = 50,
                       before: UUID | None = None):
    return service.list_conversations(workspace_id, digest, limit, before)


@router.get("/{conversation_id}", response_model=Conversation)
def detail(workspace_id: UUID, conversation_id: UUID, digest: Digest):
    return service.detail(workspace_id, digest, conversation_id)


@router.get("/{conversation_id}/turns", response_model=HistoryPage)
def history(workspace_id: UUID, conversation_id: UUID, digest: Digest,
            after: Annotated[int, Query(ge=0, le=2147483647)] = 0, limit: Limit = 50):
    return service.history(workspace_id, digest, conversation_id, after, limit)


@router.post("/{conversation_id}/turns", response_model=TurnResponse)
def turn(workspace_id: UUID, conversation_id: UUID, body: TurnRequest, digest: Digest):
    return service.turn(workspace_id, digest, conversation_id, body)
