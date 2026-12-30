"""One laboratory per database. Use PostgreSQL for a shared deployment."""
import os
from pathlib import Path

from sqlalchemy import create_engine, event
from sqlalchemy.orm import DeclarativeBase, Session

ROOT = Path(__file__).resolve().parents[1]
DATABASE_URL = os.environ.get("FIXIN_DATABASE_URL")
if not DATABASE_URL:
    directory = Path(os.environ.get("FIXIN_DATA_DIR", ROOT / ".local"))
    directory.mkdir(parents=True, mode=0o700, exist_ok=True)
    DATABASE_URL = f"sqlite:///{directory / 'fixin.sqlite3'}"
if DATABASE_URL.startswith("postgresql://"):
    DATABASE_URL = DATABASE_URL.replace("postgresql://", "postgresql+psycopg://", 1)

engine = create_engine(DATABASE_URL, pool_pre_ping=True)
if engine.dialect.name == "sqlite":
    @event.listens_for(engine, "connect")
    def enable_integrity(connection, _):
        connection.execute("PRAGMA busy_timeout=8000")
        connection.execute("PRAGMA foreign_keys=ON")


class Base(DeclarativeBase):
    pass


def get_db():
    with Session(engine, expire_on_commit=False) as db:
        yield db
