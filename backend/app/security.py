"""Passwords and tokens."""

import base64
import hashlib
import hmac
import secrets
from datetime import timedelta

import jwt
from fastapi import Depends, Request
from sqlalchemy.orm import Session

from .config import JWT_SECRET, TOKEN_DAYS
from .db import get_db
from .errors import ServiceError
from .models import User, now

SCRYPT = {"n": 2**14, "r": 8, "p": 1}


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, **SCRYPT)
    return f"{base64.b64encode(salt).decode()}${base64.b64encode(digest).decode()}"


def verify_password(password: str, stored: str) -> bool:
    salt, digest = (base64.b64decode(part) for part in stored.split("$"))
    return hmac.compare_digest(hashlib.scrypt(password.encode(), salt=salt, **SCRYPT), digest)


# Checked when the email is unknown, so timing does not reveal who has an account.
DUMMY_HASH = hash_password("no-such-user")


def create_token(user: User) -> str:
    return jwt.encode({"sub": user.id, "exp": now() + timedelta(days=TOKEN_DAYS)}, JWT_SECRET, algorithm="HS256")


def user_id_from_header(header: str | None) -> str | None:
    """The user id in a valid 'Bearer <token>' header, otherwise None."""
    scheme, _, token = (header or "").partition(" ")
    if scheme.lower() != "bearer":
        return None
    try:
        claims = jwt.decode(token.strip(), JWT_SECRET, algorithms=["HS256"], options={"require": ["sub", "exp"]})
    except jwt.InvalidTokenError:
        return None
    return claims["sub"]


def current_user(request: Request, db: Session = Depends(get_db)) -> User:
    user_id = user_id_from_header(request.headers.get("authorization"))
    user = db.get(User, user_id) if user_id else None
    if user is None:
        raise ServiceError("UNAUTHORIZED", "Log in or send a valid Bearer token.", 401)
    return user
