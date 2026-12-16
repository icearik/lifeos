CREATE SCHEMA IF NOT EXISTS identity;
CREATE TABLE identity.users (
 user_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
 email text NOT NULL UNIQUE CHECK (email = lower(email)),
 password_hash text NOT NULL,
 created_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE identity.workspaces (
 workspace_id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
 name text NOT NULL CHECK (length(name) BETWEEN 1 AND 100)
);
CREATE TABLE identity.memberships (
 user_id uuid REFERENCES identity.users ON DELETE CASCADE,
 workspace_id uuid REFERENCES identity.workspaces ON DELETE CASCADE,
 role text NOT NULL CHECK (role IN ('owner','member')),
 PRIMARY KEY (user_id, workspace_id)
);
CREATE TABLE identity.sessions (
 token_hash text PRIMARY KEY,
 user_id uuid NOT NULL REFERENCES identity.users ON DELETE CASCADE,
 expires_at timestamptz NOT NULL
);
CREATE INDEX ON identity.sessions (expires_at);
DO $$ BEGIN
 IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname='lifeos_identity') THEN
 CREATE ROLE lifeos_identity LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOREPLICATION NOBYPASSRLS;
 END IF;
END $$;
REVOKE ALL ON SCHEMA identity FROM PUBLIC;
GRANT USAGE ON SCHEMA identity TO lifeos_identity;
GRANT SELECT, INSERT ON identity.users, identity.workspaces, identity.memberships TO lifeos_identity;
GRANT SELECT, INSERT, DELETE ON identity.sessions TO lifeos_identity;
