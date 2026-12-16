import os
import uuid
import pytest

@pytest.mark.skipif(os.getenv('RUN_IDENTITY_DB_TESTS')!='1',reason='requires migrated DB and restricted login')
def test_identity_lifecycle():
    from fastapi.testclient import TestClient
    from app.main import app
    c=TestClient(app)
    def register():
        body={'email':f'{uuid.uuid4()}@example.com','password':'synthetic-password-123'}
        r=c.post('/v1/auth/register',json=body); assert r.status_code==201,r.text
        ws=r.json()['workspace_id']
        assert c.post('/v1/auth/register',json=body).status_code==409
        r=c.post('/v1/auth/login',json=body); assert r.status_code==200,r.text
        return ws,{'Authorization':'Bearer '+r.json()['access_token']}
    a,ha=register(); b,hb=register()
    assert a!=b
    assert c.get('/v1/me').status_code==401
    assert [w['workspace_id'] for w in c.get('/v1/workspaces',headers=ha).json()]==[a]
    assert [w['workspace_id'] for w in c.get('/v1/workspaces',headers=hb).json()]==[b]
    assert c.post('/v1/auth/logout',headers=ha).status_code==204
    assert c.get('/v1/me',headers=ha).status_code==401
