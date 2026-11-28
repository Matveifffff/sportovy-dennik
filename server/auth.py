import secrets
import bcrypt
from fastapi import Header, HTTPException, status
from server.db import get_connection

ACTIVE_TOKENS: dict[str, dict] = {}


def verify_password(plain_password: str, hashed_password: str) -> bool:
    return bcrypt.checkpw(plain_password.encode("utf-8"), hashed_password.encode("utf-8"))


def create_access_token(user_data: dict) -> str:
    token = secrets.token_hex(32)
    ACTIVE_TOKENS[token] = user_data
    return token


def revoke_token(token: str):
    ACTIVE_TOKENS.pop(token, None)


def get_current_user(authorization: str = Header(None)) -> dict:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Chýbajúci alebo neplatný autorizačný token."
        )
    token = authorization.split(" ", 1)[1].strip()
    user = ACTIVE_TOKENS.get(token)
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Neplatný alebo expirovaný token. Prihláste sa znova."
        )
    return user


def require_admin(user: dict):
    if user.get("role") != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Prístup zamietnutý. Vyžaduje sa rola 'admin'."
        )


def get_user_group_ids(user_id: int) -> list[int]:
    conn = get_connection()
    try:
        rows = conn.execute(
            "SELECT group_id FROM user_groups WHERE user_id = ?;",
            [user_id]
        ).fetchall()
        return [r[0] for r in rows]
    finally:
        conn.close()