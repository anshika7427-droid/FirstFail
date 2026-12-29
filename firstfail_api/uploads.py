"""Short-lived, account-bound ZIP staging for small HTTP request limits."""
import base64
import binascii
import secrets
import time

from fastapi import Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import ForeignKey, delete, func, select, text
from sqlalchemy.orm import Mapped, mapped_column

from .accounts import Account, throttle
from .database import Base, transaction
from . import limits

MAX = 15_000_000
PART = 3_000_000


class Part(Base):
    __tablename__ = 'ff_upload_parts'
    username: Mapped[str] = mapped_column(ForeignKey('ff_accounts.username'), primary_key=True)
    number: Mapped[int] = mapped_column(primary_key=True)
    ticket: Mapped[str]
    expires: Mapped[int] = mapped_column(index=True)
    data: Mapped[bytes]


class Chunk(BaseModel):
    ticket: str = Field(default='', max_length=64)
    number: int = Field(ge=0, lt=5)
    data: str = Field(min_length=4, max_length=4_000_000)


def capacity(db, size, source, replacing=None):
    if not limits.hosted():
        return
    if db.get_bind().dialect.name == 'postgresql':
        db.execute(text('SELECT pg_advisory_xact_lock(1683008)'))
    used = db.scalar(select(func.sum(func.length(Part.data)))) or 0
    query = select(func.sum(func.length(source.archive)))
    if replacing:
        query = query.where(source.slug != replacing)
    used += db.scalar(query) or 0
    if used + size > 300_000_000:
        raise HTTPException(507, 'Free archive storage full. Disconnect unused sources.')


def consume(engine, user, ticket):
    with transaction(engine, write=True) as db:
        db.execute(select(Account).where(Account.username == user).with_for_update())
        rows = db.scalars(select(Part).where(Part.username == user, Part.ticket == ticket,
                          Part.expires > time.time()).order_by(Part.number)).all()
        if not rows or any(p.number != i for i,p in enumerate(rows)):
            raise HTTPException(409, 'Upload incomplete or expired. Select the ZIP again.')
        data = b''.join(p.data for p in rows)
        db.execute(delete(Part).where(Part.username == user))
        return data


def install(app, engine, current, source):
    @app.post('/uploads')
    def upload(body: Chunk, user=Depends(current)):
        throttle(engine,"upload",user,20)
        try:
            data = base64.b64decode(body.data, validate=True)
        except (ValueError, binascii.Error):
            raise HTTPException(422, 'Invalid chunk encoding.')
        now = int(time.time())
        with transaction(engine, write=True) as db:
            db.execute(select(Account).where(Account.username == user).with_for_update())
            db.execute(delete(Part).where(Part.expires <= now))
            if body.number == 0:
                if not data.startswith(b'PK\x03\x04'):
                    raise HTTPException(422, 'Choose a valid project ZIP.')
                db.execute(delete(Part).where(Part.username == user))
                ticket = secrets.token_urlsafe(24)
            else:
                previous = db.get(Part, (user, body.number - 1))
                if not previous or previous.ticket != body.ticket or len(previous.data) != PART:
                    raise HTTPException(409, 'Upload expired or chunks out of order.')
                ticket = previous.ticket
            capacity(db, len(data), source)
            db.add(Part(username=user, number=body.number, ticket=ticket, expires=now+900, data=data))
        return {'ticket': ticket}
