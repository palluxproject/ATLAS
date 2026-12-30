import base64
import hashlib
import os
import secrets
from datetime import datetime, timedelta, timezone

import jwt
from fastapi import Depends, HTTPException
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials

from app.database import get_connection
from app.models import get_user_by_id, is_token_revoked

security = HTTPBearer()

ALGORITHM = "HS256"
SCRYPT_N, SCRYPT_R, SCRYPT_P = 2 ** 14, 8, 1


def get_secret_key():
    secret = os.getenv("ATLAS_JWT_SECRET", "")

    if len(secret) < 32:
        raise RuntimeError(
            "ATLAS_JWT_SECRET must be set in .env and be at least 32 characters. "
            'Generate one with: python -c "import secrets; print(secrets.token_hex(32))"'
        )

    return secret


def token_lifetime():
    return timedelta(minutes=int(os.getenv("ATLAS_TOKEN_EXPIRE_MINUTES", "60")))


def _scrypt(password, salt):
    return hashlib.scrypt(
        password.encode("utf-8"), salt=salt, n=SCRYPT_N, r=SCRYPT_R, p=SCRYPT_P
    )


def hash_password(password):
    salt = secrets.token_bytes(16)
    digest = _scrypt(password, salt)

    return "$".join([
        "scrypt",
        base64.b64encode(salt).decode(),
        base64.b64encode(digest).decode()
    ])


def verify_password(password, password_hash):
    _, salt, digest = password_hash.split("$")

    return secrets.compare_digest(
        _scrypt(password, base64.b64decode(salt)),
        base64.b64decode(digest)
    )


def create_access_token(user_id):
    now = datetime.now(timezone.utc)

    payload = {
        "sub": str(user_id),
        "iat": now,
        "exp": now + token_lifetime(),
        "jti": secrets.token_hex(16)
    }

    return jwt.encode(payload, get_secret_key(), algorithm=ALGORITHM)


def _unauthorized():
    return HTTPException(
        status_code=401,
        detail="Invalid or expired token",
        headers={"WWW-Authenticate": "Bearer"}
    )


def get_token_payload(
    credentials: HTTPAuthorizationCredentials = Depends(security)
):
    try:
        payload = jwt.decode(
            credentials.credentials,
            get_secret_key(),
            algorithms=[ALGORITHM],
            options={"require": ["sub", "exp", "jti"]}
        )
    except jwt.InvalidTokenError:
        raise _unauthorized()

    conn = get_connection()
    revoked = is_token_revoked(conn, payload["jti"])
    conn.close()

    if revoked:
        raise _unauthorized()

    return payload


def get_current_user(payload: dict = Depends(get_token_payload)):
    conn = get_connection()
    user = get_user_by_id(conn, int(payload["sub"]))
    conn.close()

    if user is None:
        raise _unauthorized()

    return {
        "id": user["id"],
        "email": user["email"],
        "created_at": user["created_at"]
    }
