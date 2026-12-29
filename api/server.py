import base64
import hmac
import os
from fastapi import FastAPI

url = os.environ.get('DATABASE_URL') or os.environ['POSTGRES_URL']
os.environ['FIRSTFAIL_ORIGIN'] = 'https://firstfail.vercel.app'
os.environ['FIRSTFAIL_VERCEL'] = '1'
os.environ.setdefault('FIRSTFAIL_TOKEN_KEY', base64.urlsafe_b64encode(
    hmac.digest(url.encode(), b'FirstFail GitHub vault v1', 'sha256')).decode())

from firstfail_api.main import create_app

app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
backend = create_app(url.replace('postgres://', 'postgresql://', 1))
from fastapi import Request, Response
from vercel.queue import accept_and_handle
import worker


@app.post('/api/server')
async def queue_delivery(request: Request):
    if (request.headers.get('ce-type') != 'com.vercel.queue.v2beta' or
            request.headers.get('ce-vqsqueuename') != 'firstfail-push'):
        return Response(status_code=403)
    await accept_and_handle(await request.body(), dict(request.headers))
    return Response(status_code=204)


app.mount('/api', backend)
