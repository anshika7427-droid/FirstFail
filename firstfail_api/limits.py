"""Persistent account limits and hosted-mode checks."""
import os
from pathlib import Path
import re
import time
from fastapi import HTTPException
from sqlalchemy import ForeignKey, func, select
from sqlalchemy.orm import Mapped, mapped_column
from .database import Base, Cycle, transaction
from .accounts import Account, Owner


class Usage(Base):
    __tablename__ = 'ff_run_usage'
    username: Mapped[str] = mapped_column(ForeignKey('ff_accounts.username'), primary_key=True)
    hour: Mapped[int]
    attempts: Mapped[int]


def hosted():
    return bool(os.getenv('FIRSTFAIL_ORIGIN'))


def runner_target():
    target = os.getenv('FIRSTFAIL_RUNNER_HOST','')
    if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9.-]{0,252}',target) or target in ('localhost','127.0.0.1'):
        raise HTTPException(503,'A separate runner host is required.')
    base = Path.home()/'.config'/'firstfail'
    if not all((base/name).is_file() for name in ('runner_key','runner_hosts')):
        raise HTTPException(503,'Runner authentication is not configured.')
    return target, base


def project_slot(db, user):
    if hosted():
        db.execute(select(Account).where(Account.username==user).with_for_update())
        count = db.scalar(select(func.count()).select_from(Owner).where(Owner.username==user))
        if count>=10:
            raise HTTPException(429,'Hosted account limit reached (10 projects).')


def cycle_slot(db, slug):
    if hosted():
        count = db.scalar(select(func.count()).select_from(Cycle).where(Cycle.project==slug))
        if count>=200:
            raise HTTPException(429,'Hosted project limit reached (200 cycles).')


def reserve(engine, slug, creator):
    if not hosted():
        return
    if not os.getenv('FIRSTFAIL_VERCEL'):
        runner_target()
    with transaction(engine,write=True) as db:
        user=creator or db.get(Owner,slug).username
        db.execute(select(Account).where(Account.username==user).with_for_update())
        hour=int(time.time()//3600)
        usage=db.get(Usage,user)
        if usage is None:
            usage=Usage(username=user,hour=hour,attempts=0)
            db.add(usage)
        if usage.hour!=hour:
            usage.hour,usage.attempts=hour,0
        if usage.attempts>=12:
            raise HTTPException(429,'Hourly test run limit reached. Try again next hour.')
        usage.attempts+=1
