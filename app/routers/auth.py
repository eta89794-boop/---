from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError

from ..models import User
from ..schemas import PasswordUpdate, ProfileUpdate, Token, UserCreate, UserRead
from ..security import COOKIE_NAME, PASSWORDS, CurrentUser, Db, set_session

router = APIRouter(prefix="/api/auth", tags=["Тіркелу және кіру"])


def commit_user(db: Db) -> None:
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Бұл логинді басқа пайдаланушы тіркеген.")


def add_user(db: Db, data: UserCreate, role: str = "buyer") -> User:
    user = User(username=data.username, display_name=data.display_name,
                password_hash=PASSWORDS.hash(data.password), role=role)
    db.add(user)
    commit_user(db)
    return user


@router.post("/register", response_model=UserRead, status_code=201)
def register(data: UserCreate, db: Db):
    return add_user(db, data, role=data.role)


@router.post("/token", response_model=Token)
def login(form: Annotated[OAuth2PasswordRequestForm, Depends()], request: Request, response: Response, db: Db):
    user = db.scalar(select(User).where(User.username == form.username.strip().lower()))
    invalid_password = "\x00" in form.password or len(form.password.encode("utf-8")) > 72
    if user is None or invalid_password or not PASSWORDS.verify(form.password, user.password_hash):
        raise HTTPException(401, "Логин немесе құпиясөз дұрыс емес.", headers={"WWW-Authenticate": "Bearer"})
    return Token(access_token=set_session(user, request, response))


@router.get("/me", response_model=UserRead)
def profile(user: CurrentUser):
    return user


@router.patch("/me", response_model=UserRead)
def update_profile(data: ProfileUpdate, user: CurrentUser, db: Db):
    if data.display_name is not None:
        user.display_name = data.display_name
    if data.username is not None:
        user.username = data.username
    commit_user(db)
    return user


@router.put("/password", response_model=Token)
def change_password(data: PasswordUpdate, request: Request, response: Response, user: CurrentUser, db: Db):
    if not PASSWORDS.verify(data.current_password, user.password_hash):
        raise HTTPException(422, "Қазіргі құпиясөз дұрыс емес.")
    new_hash = PASSWORDS.hash(data.new_password)
    result = db.execute(update(User).where(User.id == user.id, User.password_hash == user.password_hash)
                        .values(password_hash=new_hash))
    if result.rowcount != 1:
        db.rollback()
        raise HTTPException(409, "Құпиясөз өзгеріп үлгерді. Қайта кіріңіз.")
    db.commit()
    return Token(access_token=set_session(user, request, response))


@router.post("/logout", status_code=204, response_class=Response)
def logout(response: Response):
    response.delete_cookie(COOKIE_NAME, samesite="strict", httponly=True)
