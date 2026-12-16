from app.security import hash_password, verify_password, new_token, token_digest

def test_password():
    a=hash_password('long-password-123'); b=hash_password('long-password-123')
    assert a!=b and verify_password(a,'long-password-123')
    assert not verify_password(a,'wrong') and not verify_password('invalid','wrong')

def test_tokens():
    a,d=new_token(); b,e=new_token()
    assert a!=b and d!=e and d==token_digest(a) and a!=d
