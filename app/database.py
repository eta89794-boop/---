import os
from collections.abc import Iterator
from pathlib import Path

from sqlalchemy import URL, create_engine, event, inspect, text
from sqlalchemy.orm import DeclarativeBase, Session

from .i18n import catalog_text

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data"
DB_PATH = Path(os.environ.get("DALA_DAMI_DB", DATA_DIR / "shop.sqlite3"))
engine = create_engine(URL.create("sqlite", database=str(DB_PATH)), connect_args={"timeout": 10})


class Base(DeclarativeBase):
    pass


@event.listens_for(engine, "connect")
def configure_sqlite(connection, _):
    connection.execute("PRAGMA foreign_keys = ON")
    connection.create_function("unicode_fold", 1, str.casefold, deterministic=True)
    connection.create_function("catalog_ru", 1, lambda value: catalog_text(value, "ru"), deterministic=True)


def get_db() -> Iterator[Session]:
    with Session(engine, expire_on_commit=False) as session:
        yield session


def begin_write(db: Session) -> None:
    db.execute(text("BEGIN IMMEDIATE"))


def initialize_database() -> None:
    from .models import Setting
    from .seed import seed_catalog

    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        begin_write(db)
        submission_columns = inspect(db.connection()).get_columns("product_submissions")
        if all(column["name"] != "withdrawn" for column in submission_columns):
            db.execute(text("ALTER TABLE product_submissions ADD COLUMN withdrawn BOOLEAN NOT NULL DEFAULT 0"))
        if db.get(Setting, "catalog_initialized") is None:
            seed_catalog(db)
            db.add(Setting(key="catalog_initialized"))
        db.commit()
