"""Credential storage for private GitHub sources."""
import os
from pathlib import Path
from cryptography.fernet import Fernet, InvalidToken
from sqlalchemy import ForeignKey
from sqlalchemy.orm import Mapped, mapped_column
from fastapi import HTTPException
from .database import Base


class Credential(Base):
    __tablename__ = 'ff_github_credentials'
    slug: Mapped[str] = mapped_column(ForeignKey('ff_projects.slug'), primary_key=True)
    ciphertext: Mapped[bytes]


def vault():
    key = os.getenv('FIRSTFAIL_TOKEN_KEY')
    if not key:
        if os.getenv('FIRSTFAIL_ORIGIN'):
            raise HTTPException(503,'Server token encryption is not configured.')
        path = Path(__file__).parent/'.local'/'github.key'
        path.parent.mkdir(exist_ok=True)
        if not path.exists():
            with path.open('xb') as handle:
                os.chmod(path,0o600)
                handle.write(Fernet.generate_key())
        key = path.read_bytes()
    return Fernet(key)


def seal(slug,repo,token):
    return vault().encrypt(f'{slug}\n{repo}\n{token}'.encode())


def read(record,repo):
    if record is None:
        return ''
    try:
        slug,stored,token = vault().decrypt(record.ciphertext).decode().split('\n')
        if (slug,stored)==(record.slug,repo):
            return token
    except (InvalidToken, ValueError):
        pass
    raise HTTPException(409,'Reconnect GitHub with a fresh token.')
