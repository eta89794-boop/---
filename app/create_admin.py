import logging
import os
from getpass import getpass

from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from .database import begin_write, engine, initialize_database
from .models import User
from .routers.auth import add_user
from .schemas import UserCreate


logger = logging.getLogger(__name__)


def initialize_admin() -> None:
    password = os.environ.get("DALA_DAMI_ADMIN_PASSWORD")
    if password is None:
        return

    try:
        data = UserCreate(
            username=os.environ.get("DALA_DAMI_ADMIN_USERNAME", "dala-admin"),
            display_name="Дала Дәмі әкімшісі",
            password=password,
        )
    except ValidationError:
        logger.warning("Invalid DALA_DAMI_ADMIN_USERNAME or DALA_DAMI_ADMIN_PASSWORD; admin setup skipped.")
        return

    with Session(engine) as db:
        begin_write(db)
        user = db.scalar(select(User).where(User.username == data.username))
        if user is None:
            add_user(db, data, role="admin")
        elif user.role != "admin":
            logger.warning("The configured admin username belongs to a non-admin account. Choose a different username.")


def main():
    initialize_database()
    try:
        data = UserCreate(username=input("Әкімші логині: "), display_name=input("Аты: "),
                          password=getpass("Құпиясөз (кемінде 8 таңба): "))
        with Session(engine) as db:
            add_user(db, data, role="admin")
    except ValidationError as error:
        for item in error.errors(include_input=False):
            print(f"{item['loc'][0]} — {item['msg']}")
        raise SystemExit(1)
    except HTTPException as error:
        raise SystemExit(error.detail) from None
    print("Әкімші тіркелді.")


if __name__ == "__main__":
    main()
