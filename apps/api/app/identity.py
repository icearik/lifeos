"""Local identity API. Financial data is deliberately not exposed yet."""
import os
from contextlib import contextmanager
from fastapi import APIRouter, Depends, HTTPException, Response
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, EmailStr, Field, ConfigDict
from .security import hash_password, verify_password, new_token, token_digest

router = APIRouter(prefix='/v1', tags=['identity'])
bearer = HTTPBearer(auto_error=False)
# Equalize the expensive verification path for unknown emails.
DUMMY = hash_password('not-a-real-user-password')

class Credentials(BaseModel):
    model_config = ConfigDict(extra='forbid')
    email: EmailStr
    password: str = Field(min_length=12, max_length=128)

@contextmanager
def connection():
    import psycopg
    from psycopg.rows import dict_row
    url = os.getenv('IDENTITY_DATABASE_URL')
    if not url:
        raise HTTPException(503, 'Identity service not configured')
    with psycopg.connect(url, connect_timeout=5, row_factory=dict_row) as conn:
        if conn.execute('SELECT current_user AS name').fetchone()['name'] != 'lifeos_identity':
            raise HTTPException(503, 'Incorrect identity database role')
        conn.execute("SET LOCAL statement_timeout = '5s'")
        yield conn

def credential(auth: HTTPAuthorizationCredentials = Depends(bearer)):
    if not auth or len(auth.credentials) > 128:
        raise HTTPException(401, 'Invalid session', headers={'WWW-Authenticate':'Bearer'})
    return token_digest(auth.credentials)

def current_user(conn, digest):
    row = conn.execute('SELECT u.user_id,u.email FROM identity.sessions s JOIN identity.users u USING(user_id) WHERE s.token_hash=%s AND s.expires_at>now()', (digest,)).fetchone()
    if not row:
        raise HTTPException(401, 'Invalid session', headers={'WWW-Authenticate':'Bearer'})
    return row

@router.post('/auth/register', status_code=201)
def register(body: Credentials):
    from psycopg.errors import UniqueViolation
    encoded = hash_password(body.password)
    try:
        with connection() as conn:
            user = conn.execute('INSERT INTO identity.users(email,password_hash) VALUES (%s,%s) RETURNING user_id,email', (str(body.email).lower(), encoded)).fetchone()
            ws = conn.execute("INSERT INTO identity.workspaces(name) VALUES ('Personal') RETURNING workspace_id").fetchone()
            conn.execute("INSERT INTO identity.memberships(user_id,workspace_id,role) VALUES (%s,%s,'owner')", (user['user_id'],ws['workspace_id']))
    except UniqueViolation:
        raise HTTPException(409, 'Registration unavailable') from None
    return {**user, **ws}

@router.post('/auth/login')
def login(body: Credentials, response: Response):
    with connection() as conn:
        user = conn.execute('SELECT user_id,password_hash FROM identity.users WHERE email=%s',(str(body.email).lower(),)).fetchone()
        if not verify_password(user['password_hash'] if user else DUMMY, body.password) or not user:
            raise HTTPException(401, 'Invalid credentials')
        token, digest = new_token()
        conn.execute("INSERT INTO identity.sessions(token_hash,user_id,expires_at) VALUES (%s,%s,now()+interval '12 hours')", (digest,user['user_id']))
    response.headers['Cache-Control'] = 'no-store'
    return {'access_token':token,'token_type':'bearer','expires_in':43200}

@router.post('/auth/logout', status_code=204)
def logout(digest: str = Depends(credential)):
    with connection() as conn:
        conn.execute('DELETE FROM identity.sessions WHERE token_hash=%s',(digest,))
    return Response(status_code=204)

@router.get('/me')
def me(digest: str = Depends(credential)):
    with connection() as conn:
        return current_user(conn,digest)

@router.get('/workspaces')
def workspaces(digest: str = Depends(credential)):
    with connection() as conn:
        user = current_user(conn,digest)
        return conn.execute('SELECT w.workspace_id,w.name,m.role FROM identity.memberships m JOIN identity.workspaces w USING(workspace_id) WHERE m.user_id=%s ORDER BY w.workspace_id',(user['user_id'],)).fetchall()
