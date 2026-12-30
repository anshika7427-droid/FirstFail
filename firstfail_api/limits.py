"""Persistent account limits and hosted-mode checks."""
import os
from pathlib import Path
import re
from fastapi import HTTPException
from sqlalchemy import func, select
from .accounts import Account, Owner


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


def check_runner():
    if hosted() and not os.getenv('FIRSTFAIL_VERCEL'):
        runner_target()
