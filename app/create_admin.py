from getpass import getpass

from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy.orm import Session

from .database import engine, initialize_database
from .routers.auth import add_user
from .schemas import UserCreate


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
