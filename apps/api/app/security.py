"""Password hashing and opaque session credentials."""
import hashlib
import secrets
from argon2 import PasswordHasher
from argon2.exceptions import VerificationError, InvalidHashError

hasher = PasswordHasher()

def hash_password(password):
    return hasher.hash(password)

def verify_password(encoded, password):
    try:
        return hasher.verify(encoded, password)
    except (VerificationError, InvalidHashError):
        return False

def token_digest(token):
    return hashlib.sha256(token.encode()).hexdigest()

def new_token():
    token = secrets.token_urlsafe(32)
    return token, token_digest(token)
