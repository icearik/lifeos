-- Apply once after 007, as the trusted migration owner, in one transaction.
CREATE SCHEMA conversation;
REVOKE ALL ON SCHEMA conversation FROM PUBLIC;
GRANT USAGE ON SCHEMA conversation TO lifeos_tenant;

CREATE TABLE conversation.conversations (
    conversation_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
    workspace_id uuid NOT NULL REFERENCES identity.workspaces ON DELETE CASCADE,
    user_id uuid NOT NULL REFERENCES identity.users ON DELETE CASCADE,
    version integer NOT NULL DEFAULT 0 CHECK (version >= 0),
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (conversation_id, workspace_id, user_id)
);
CREATE INDEX conversations_owner_created
    ON conversation.conversations (workspace_id, user_id, created_at DESC, conversation_id DESC);

CREATE TABLE conversation.turns (
    conversation_id uuid NOT NULL,
    workspace_id uuid NOT NULL,
    user_id uuid NOT NULL,
    turn_index integer NOT NULL CHECK (turn_index > 0),
    client_turn_id uuid NOT NULL,
    request_id uuid NOT NULL,
    -- Only user-supplied input and validated metadata, not retrieved evidence.
    original_question text NOT NULL CHECK (length(original_question) BETWEEN 1 AND 1800),
    account_id uuid,
    reply_month text CHECK (reply_month ~ '^[0-9]{4}-(0[1-9]|1[0-2])$' AND left(reply_month,4) <> '0000'),
    reply_previous_month text CHECK (reply_previous_month ~ '^[0-9]{4}-(0[1-9]|1[0-2])$' AND left(reply_previous_month,4) <> '0000'),
    status text NOT NULL CHECK (status IN ('clarification_required','abstained','evidence_rendered')),
    clarification_intent text CHECK (clarification_intent IN ('cashflow','spending','compare')),
    created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (conversation_id, turn_index),
    UNIQUE (conversation_id, client_turn_id),
    FOREIGN KEY (conversation_id, workspace_id, user_id)
        REFERENCES conversation.conversations (conversation_id, workspace_id, user_id) ON DELETE CASCADE,
    CHECK ((status = 'clarification_required') = (clarification_intent IS NOT NULL)),
    CHECK (reply_previous_month IS NULL OR (reply_month IS NOT NULL AND reply_previous_month <> reply_month))
);

REVOKE ALL ON conversation.conversations, conversation.turns FROM PUBLIC;
ALTER TABLE conversation.conversations ENABLE ROW LEVEL SECURITY;
ALTER TABLE conversation.turns ENABLE ROW LEVEL SECURITY;

-- Both membership and the individual owner must match: workspace membership alone
-- never grants access to someone else's conversations.
CREATE POLICY own_conversations ON conversation.conversations TO lifeos_tenant
    USING (workspace_id = (SELECT identity.active_workspace())
        AND user_id = (SELECT identity.session_user_id()))
    WITH CHECK (workspace_id = (SELECT identity.active_workspace())
        AND user_id = (SELECT identity.session_user_id()));
CREATE POLICY own_turns ON conversation.turns TO lifeos_tenant
    USING (workspace_id = (SELECT identity.active_workspace())
        AND user_id = (SELECT identity.session_user_id()))
    WITH CHECK (workspace_id = (SELECT identity.active_workspace())
        AND user_id = (SELECT identity.session_user_id()));

GRANT SELECT ON conversation.conversations, conversation.turns TO lifeos_tenant;
GRANT INSERT (workspace_id, user_id) ON conversation.conversations TO lifeos_tenant;
GRANT UPDATE (version, updated_at) ON conversation.conversations TO lifeos_tenant;
GRANT INSERT (conversation_id, workspace_id, user_id, turn_index, client_turn_id,
    request_id, original_question, account_id, reply_month, reply_previous_month,
    status, clarification_intent) ON conversation.turns TO lifeos_tenant;
-- No DELETE, no turn UPDATE, no ownership changes. The role's default transaction
-- mode remains read-only and existing finance/document privileges are unchanged.
