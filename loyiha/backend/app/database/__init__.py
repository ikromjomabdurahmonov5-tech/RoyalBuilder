from contextlib import contextmanager

from sqlalchemy import create_engine, event, inspect, text
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from ..config import settings


class Base(DeclarativeBase):
    pass


_url = settings.DATABASE_URL
if _url.startswith("postgres://"):
    _url = _url.replace("postgres://", "postgresql+psycopg2://", 1)
elif _url.startswith("postgresql://"):
    _url = _url.replace("postgresql://", "postgresql+psycopg2://", 1)
IS_SQLITE = _url.startswith("sqlite")
engine = create_engine(_url, pool_pre_ping=True,
                       **({"connect_args": {"check_same_thread": False}} if IS_SQLITE else {"pool_size": 10, "max_overflow": 20}))

if IS_SQLITE:
    @event.listens_for(engine, "connect")
    def _pragma(dbapi, _):
        c = dbapi.cursor()
        c.execute("PRAGMA journal_mode=WAL")
        c.execute("PRAGMA foreign_keys=ON")
        c.execute("PRAGMA busy_timeout=15000")
        c.close()

SessionLocal = sessionmaker(engine, expire_on_commit=False)


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


@contextmanager
def session_scope():
    db = SessionLocal()
    try:
        yield db
        db.commit()
    except BaseException:
        db.rollback()
        raise
    finally:
        db.close()


def init_db():
    from .. import models  # noqa: F401
    Base.metadata.create_all(engine)
    for table, col in (("bot_templates", "tariffs"), ("bots", "tariff")):
        if col not in {c["name"] for c in inspect(engine).get_columns(table)}:
            with engine.begin() as conn:
                conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {col} JSON"))
    # eski bazaga yangi ustunni qo'shish
    if "admin_id" not in {c["name"] for c in inspect(engine).get_columns("bots")}:
        with engine.begin() as conn:
            conn.execute(text("ALTER TABLE bots ADD COLUMN admin_id BIGINT"))
