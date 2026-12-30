import logging
import base64
import hmac
import os
from fastapi import FastAPI

# GitHub private archive redirect URLs carry short-lived authorization.
for name in ('httpx', 'httpx2', 'httpcore', 'httpcore2'):
    logging.getLogger(name).setLevel(logging.WARNING)

url = os.environ.get('DATABASE_URL') or os.environ['POSTGRES_URL']
os.environ['FIRSTFAIL_ORIGIN'] = 'https://firstfail.vercel.app'
os.environ['FIRSTFAIL_VERCEL'] = '1'
# Public web client ID, restricted to the production origin in Google Cloud.
os.environ.setdefault('FIRSTFAIL_GOOGLE_CLIENT_ID',
    '819675645183-loumuqnhrtut9s3ttsavvtif6n65i7ek.apps.googleusercontent.com')
os.environ.setdefault('FIRSTFAIL_TOKEN_KEY', base64.urlsafe_b64encode(
    hmac.digest(url.encode(), b'FirstFail GitHub vault v1', 'sha256')).decode())

from firstfail_api.main import create_app

app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
backend = create_app(url.replace('postgres://', 'postgresql://', 1))
app.mount('/api', backend)
