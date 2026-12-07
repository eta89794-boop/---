import hmac
import os
import secrets
from datetime import datetime, timedelta, timezone
from typing import Annotated

import jwt
from fastapi import Depends, HTTPException, Request, Response
from fastapi.security import OAuth2PasswordBearer
from passlib.context import CryptContext
from sqlalchemy.orm import Session

from .database import get_db
from .models import User

COOKIE_NAME = "dala_dami_session"
TOKEN_LIFETIME = timedelta(hours=4)
TOKEN_SECRET = os.environ.get("DALA_DAMI_SECRET_KEY") or secrets.token_urlsafe(48)
PASSWORDS = CryptContext(schemes=["bcrypt"], bcrypt__truncate_error=True)
oauth2 = OAuth2PasswordBearer(tokenUrl="/api/auth/token", auto_error=False)
Db = Annotated[Session, Depends(get_db)]


def unauthorized() -> HTTPException:
    return HTTPException(401, "Жалғастыру үшін жеке кабинетке кіріңіз.", headers={"WWW-Authenticate": "Bearer"})


def password_version(user: User) -> str:
    return hmac.digest(TOKEN_SECRET.encode(), ("password-version:" + user.password_hash).encode(), "sha256").hex()


def create_token(user: User) -> str:
    now = datetime.now(timezone.utc)
    return jwt.encode({"sub": str(user.id), "iat": now, "exp": now + TOKEN_LIFETIME, "pwd": password_version(user)},
                      TOKEN_SECRET, algorithm="HS256")


def set_session(user: User, request: Request, response: Response) -> str:
    token = create_token(user)
    response.set_cookie(COOKIE_NAME, token, httponly=True, samesite="strict",
                        secure=request.url.scheme == "https", max_age=int(TOKEN_LIFETIME.total_seconds()))
    return token


def optional_user(request: Request, db: Db, bearer: Annotated[str | None, Depends(oauth2)]) -> User | None:
    token = bearer or request.cookies.get(COOKIE_NAME)
    if not token:
        return None
    try:
        claims = jwt.decode(token, TOKEN_SECRET, algorithms=["HS256"], options={"require": ["sub", "iat", "exp", "pwd"]})
        user = db.get(User, int(claims["sub"]))
        if user is not None and hmac.compare_digest(claims["pwd"], password_version(user)):
            return user
    except (jwt.InvalidTokenError, TypeError, ValueError):
        return None
    return None


def current_user(user: Annotated[User | None, Depends(optional_user)]) -> User:
    if user is None:
        raise unauthorized()
    return user


def admin_user(user: Annotated[User, Depends(current_user)]) -> User:
    if user.role != "admin":
        raise HTTPException(403, "Бұл әрекет тек әкімшіге қолжетімді.")
    return user


def seller_user(user: Annotated[User, Depends(current_user)]) -> User:
    if user.role != "seller":
        raise HTTPException(403, "Бұл бөлім тек сатушыға қолжетімді.")
    return user


OptionalUser = Annotated[User | None, Depends(optional_user)]
CurrentUser = Annotated[User, Depends(current_user)]
AdminUser = Annotated[User, Depends(admin_user)]
SellerUser = Annotated[User, Depends(seller_user)]
