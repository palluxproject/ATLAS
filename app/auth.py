from fastapi import APIRouter, Depends, HTTPException

from app.database import get_connection
from app.models import create_user, get_user_by_email, revoke_token
from app.schemas import LoginRequest, RegisterRequest
from app.security import (
    create_access_token,
    get_current_user,
    get_token_payload,
    hash_password,
    token_lifetime,
    verify_password
)

router = APIRouter(prefix="/auth", tags=["auth"])

# Checked when the email is unknown, so both failures take about as long.
DUMMY_HASH = hash_password("not-a-real-password")


@router.post("/register", status_code=201)
def register(request: RegisterRequest):
    password_hash = hash_password(request.password)

    conn = get_connection()
    user = create_user(conn, request.email, password_hash)
    conn.close()

    if user is None:
        raise HTTPException(status_code=409, detail="Email is already registered")

    return user


@router.post("/login")
def login(request: LoginRequest):
    conn = get_connection()
    user = get_user_by_email(conn, request.email)
    conn.close()

    password_hash = user["password_hash"] if user else DUMMY_HASH

    if not verify_password(request.password, password_hash) or user is None:
        raise HTTPException(status_code=401, detail="Incorrect email or password")

    return {
        "access_token": create_access_token(user["id"]),
        "token_type": "bearer",
        "expires_in": int(token_lifetime().total_seconds())
    }


@router.get("/me")
def current_user(user: dict = Depends(get_current_user)):
    return user


@router.post("/logout", dependencies=[Depends(get_current_user)])
def logout(payload: dict = Depends(get_token_payload)):
    conn = get_connection()
    revoke_token(conn, payload["jti"], payload["exp"])
    conn.close()

    return {"message": "Logged out"}
