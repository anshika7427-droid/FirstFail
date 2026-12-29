"""A durable local SQLite database or an explicitly selected PostgreSQL database."""
from contextlib import contextmanager
import os
from pathlib import Path

from sqlalchemy import (JSON, CheckConstraint, ForeignKey, ForeignKeyConstraint, Index,
                        Integer, String, URL, create_engine, event, text)
from sqlalchemy.engine import make_url
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column

LOCAL_DB = Path(__file__).resolve().parent / '.local' / 'firstfail.db'


class Base(DeclarativeBase):
    pass


class Project(Base):
    __tablename__ = 'ff_projects'
    slug: Mapped[str] = mapped_column(String(64), primary_key=True)


class Cycle(Base):
    __tablename__ = 'ff_cycles'
    project: Mapped[str] = mapped_column(ForeignKey('ff_projects.slug'), primary_key=True)
    number: Mapped[int] = mapped_column(Integer, primary_key=True)
    status: Mapped[str] = mapped_column(String(12))
    # Store the exact pre-run snapshots so old plans never change with new history.
    plans: Mapped[dict] = mapped_column(JSON, default=dict)
    __table_args__ = (
        CheckConstraint('number > 0'),
        CheckConstraint("status IN ('planned', 'completed', 'cancelled')"),
    )


class Result(Base):
    __tablename__ = 'ff_results'
    project: Mapped[str] = mapped_column(String(64), primary_key=True)
    cycle: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(240), primary_key=True)
    duration_ms: Mapped[int] = mapped_column(Integer)
    verdict: Mapped[int] = mapped_column(Integer)
    __table_args__ = (
        ForeignKeyConstraint(['project', 'cycle'], ['ff_cycles.project', 'ff_cycles.number']),
        CheckConstraint('duration_ms > 0'), CheckConstraint('verdict IN (0, 1)'),
        Index('ix_ff_history', 'project', 'name', 'cycle'),
    )


def database_url(explicit=None):
    raw = explicit if explicit is not None else os.getenv('FIRSTFAIL_DATABASE_URL')
    if raw is None:
        return URL.create('sqlite', database=str(LOCAL_DB))
    if isinstance(raw, str) and not raw.strip():
        raise ValueError('FIRSTFAIL_DATABASE_URL is blank. Remove it or set a valid URL.')
    url = make_url(raw)
    if url.drivername in ('postgresql', 'postgresql+psycopg'):
        if not url.database:
            raise ValueError('Select a PostgreSQL database.')
        return url.set(drivername='postgresql+psycopg')
    if url.drivername == 'sqlite' and url.database and url.database != ':memory:':
        return url
    raise ValueError('Use a PostgreSQL URL or a file-backed SQLite URL.')


def engine_for(explicit=None):
    url = database_url(explicit)
    if url.drivername == 'sqlite':
        Path(url.database).parent.mkdir(parents=True, exist_ok=True)
        engine = create_engine(url, connect_args={'check_same_thread': False, 'timeout': 15})

        @event.listens_for(engine, 'connect')
        def foreign_keys(connection, _):
            connection.execute('PRAGMA foreign_keys=ON')
    else:
        engine = create_engine(url, pool_pre_ping=True, connect_args={'connect_timeout': 6},
                               hide_parameters=True)
    return engine


@contextmanager
def transaction(engine, write=False):
    with Session(engine, expire_on_commit=False) as db:
        with db.begin():
            if write and engine.dialect.name == 'sqlite':
                # Acquire the SQLite writer lock before checking the latest cycle.
                db.execute(text('BEGIN IMMEDIATE'))
            yield db
