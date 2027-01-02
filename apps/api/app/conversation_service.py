"""Owner-scoped conversation state; no evidence or model output persisted."""
from uuid import UUID

from fastapi import HTTPException

from assistant_tools.agent import Failure
from . import query_service
from .tenant import workspace_connection

_METADATA = """
    SELECT c.conversation_id, c.version, c.created_at, c.updated_at,
           t.clarification_intent, t.original_question, t.account_id
    FROM conversation.conversations c
    LEFT JOIN conversation.turns t
      ON t.conversation_id = c.conversation_id AND t.turn_index = c.version
"""
_MAX_VERSION = 2147483647


def conflict(code):
    raise HTTPException(409, {"code": code})


def pending(intent):
    if intent is None:
        return None
    # Ask for a complete pair for compare, even if one date appeared earlier:
    # the model must not infer which date belongs to which comparison slot.
    fields = ["month", "previous_month"] if intent == "compare" else ["month"]
    return {"intent": intent, "fields": fields}


def metadata(row):
    return dict(conversation_id=row[0], version=row[1], created_at=row[2],
                updated_at=row[3], pending=pending(row[4]))


def load(conn, conversation_id):
    row = conn.execute(_METADATA + " WHERE c.conversation_id = %s",
                       (conversation_id,)).fetchone()
    if row is None:
        raise HTTPException(404, "Conversation not found")
    return row


def create(workspace_id, digest):
    with workspace_connection(workspace_id, digest, write=True) as conn:
        row = conn.execute("""
            INSERT INTO conversation.conversations (workspace_id, user_id)
            VALUES (identity.active_workspace(), identity.session_user_id())
            RETURNING conversation_id, version, created_at, updated_at
        """).fetchone()
        return metadata((*row, None))


def list_conversations(workspace_id, digest, limit, before=None):
    # Keyset pagination uses immutable creation time + ID, not mutable updated_at.
    with workspace_connection(workspace_id, digest) as conn:
        args = []
        where = ""
        if before is not None:
            cursor = load(conn, before)
            where = " WHERE (c.created_at, c.conversation_id) < (%s, %s)"
            args.extend([cursor[2], cursor[0]])
        rows = conn.execute(_METADATA + where +
                            " ORDER BY c.created_at DESC, c.conversation_id DESC LIMIT %s",
                            (*args, limit + 1)).fetchall()
        return {"items": [metadata(row) for row in rows[:limit]],
                "next_before": rows[limit - 1][0] if len(rows) > limit else None}


def detail(workspace_id, digest, conversation_id):
    with workspace_connection(workspace_id, digest) as conn:
        return metadata(load(conn, conversation_id))


def history(workspace_id, digest, conversation_id, after, limit):
    with workspace_connection(workspace_id, digest) as conn:
        load(conn, conversation_id)
        rows = conn.execute("""
            SELECT turn_index, client_turn_id, request_id, original_question,
                   account_id, reply_month, reply_previous_month, status,
                   clarification_intent, created_at
            FROM conversation.turns
            WHERE conversation_id = %s AND turn_index > %s
            ORDER BY turn_index LIMIT %s
        """, (conversation_id, after, limit + 1)).fetchall()
        return {"items": [
            dict(turn_index=r[0], client_turn_id=r[1], request_id=r[2],
                 original_question=r[3], account_id=r[4],
                 clarification=({"month": r[5], **({"previous_month": r[6]} if r[6] else {})}
                                if r[5] is not None else None),
                 status=r[7], pending=pending(r[8]), created_at=r[9])
            for r in rows[:limit]],
            "next_after": rows[limit - 1][0] if len(rows) > limit else None}


def check_version(conn, row, client_turn_id, expected_version):
    if conn.execute("""
        SELECT 1 FROM conversation.turns
        WHERE conversation_id = %s AND client_turn_id = %s
    """, (row[0], client_turn_id)).fetchone():
        conflict("turn_already_committed")
    if row[1] != expected_version:
        conflict("version_conflict")
    if row[1] == _MAX_VERSION:
        conflict("conversation_full")


def require_clarification(intent, slots):
    """Validate the entire normalized plan before invoking any tool."""
    def guard(calls):
        financial = [call for call in calls if call["name"] != "documents"]
        if len(financial) != 1 or financial[0]["name"] != intent:
            raise Failure("invalid_plan", detail="clarification_intent_mismatch")
        args = financial[0]["args"]
        if any(args.get(key) != value for key, value in slots.items()):
            raise Failure("invalid_plan", detail="clarification_slot_mismatch")
    return guard


def turn(workspace_id: UUID, digest: str, conversation_id: UUID, body):
    # Phase 1: snapshot and authorize before model computation.
    with workspace_connection(workspace_id, digest) as conn:
        row = load(conn, conversation_id)
        check_version(conn, row, body.client_turn_id, body.expected_version)

    slots = None
    guard = None
    account_id = body.account_id
    original = body.question
    if body.clarification is not None:
        state = pending(row[4])
        if state is None:
            conflict("no_pending_clarification")
        slots = body.clarification.model_dump(exclude_none=True)
        if set(slots) != set(state["fields"]):
            raise HTTPException(422, {"code": "clarification_fields_required",
                                      "fields": state["fields"]})
        if row[6] is not None:
            if account_id is not None and account_id != row[6]:
                raise HTTPException(422, {"code": "clarification_account_mismatch"})
            account_id = row[6]
        original = row[5]
        # Only append schema-validated dates, never old evidence or arbitrary
        # assistant messages. Keep the original question so G8 screens it again.
        effective = original + "\nExplicit clarification: " + "; ".join(
            f"{key}={value}" for key, value in slots.items())
        guard = require_clarification(state["intent"], slots)
    else:
        effective = original

    # Phase 2: no open transaction or row lock during model/embedding calls.
    # The existing stateless service rechecks session/account and tool scope.
    result = query_service.ask(workspace_id, digest, effective, account_id,
                               plan_guard=guard)
    new_intent = None
    if result["status"] == "clarification_required":
        new_intent = result["decision"]["intent"]
        if guard is not None and new_intent != row[4]:
            raise HTTPException(502, {"code": "clarification_intent_mismatch"})

    # Phase 3: compare-and-swap plus append in ONE short transaction.
    # No evidence is returned if either write, ownership, or version check fails.
    with workspace_connection(workspace_id, digest, write=True) as conn:
        live = load(conn, conversation_id)
        check_version(conn, live, body.client_turn_id, body.expected_version)
        if account_id is not None:
            query_service.require_account(conn, workspace_id, account_id)
        updated = conn.execute("""
            UPDATE conversation.conversations SET version = version + 1,
                   updated_at = clock_timestamp()
            WHERE conversation_id = %s AND version = %s
            RETURNING version
        """, (conversation_id, body.expected_version)).fetchone()
        if updated is None:
            check_version(conn, load(conn, conversation_id), body.client_turn_id,
                          body.expected_version)
            conflict("version_conflict")
        conn.execute("""
            INSERT INTO conversation.turns
                (conversation_id, workspace_id, user_id, turn_index,
                 client_turn_id, request_id, original_question, account_id,
                 reply_month, reply_previous_month, status, clarification_intent)
            VALUES (%s, identity.active_workspace(), identity.session_user_id(),
                    %s, %s, %s, %s, %s, %s, %s, %s, %s)
        """, (conversation_id, updated[0], body.client_turn_id,
              UUID(result["request_id"]), original, account_id,
              slots.get("month") if slots else None,
              slots.get("previous_month") if slots else None,
              result["status"], new_intent))
    # Commit precedes response; final check catches session revocation after commit.
    query_service.authorize(workspace_id, digest, account_id)
    return dict(conversation_id=conversation_id, version=updated[0],
                client_turn_id=body.client_turn_id, pending=pending(new_intent),
                response=result)
