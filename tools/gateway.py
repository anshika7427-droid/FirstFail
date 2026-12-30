"""Serve the packaged React dashboard and forward only FirstFail API calls to Phase 7."""
import argparse
import mimetypes
import os
from urllib.parse import urlsplit
from pathlib import Path
import re

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware
import httpx2 as httpx
import uvicorn

# Some Windows installations associate JS with text/plain.
mimetypes.add_type('text/javascript', '.js')
mimetypes.add_type('text/css', '.css')
mimetypes.add_type('font/woff2', '.woff2')

DIST = Path(__file__).resolve().parents[1] / 'frontend' / 'dist'
PROJECT = r'projects/[a-z0-9][a-z0-9_-]{0,63}'
CYCLE = PROJECT + r'/cycles/[1-9][0-9]{0,9}'
ROUTES = {
    'GET': (PROJECT + '/source', 'auth/me', 'auth/providers', 'runner/tests', 'health', 'projects', PROJECT + '/cycles', PROJECT + '/trends', CYCLE),
    'POST': ('github/verify', 'uploads', 'imports', PROJECT + '/source/disconnect', PROJECT + '/source/run', PROJECT + '/source/watch', 'auth/enable-mail', 'auth/forgot', 'auth/mail-confirm', 'auth/google', 'auth/reset', 'auth/recovery', 'auth/signup', 'auth/login', 'auth/logout', CYCLE + '/run', 'projects', PROJECT + '/plans', CYCLE + '/cancel'),
    'PUT': (CYCLE + '/results',),
}


def create_app(api_port=8000, transport=None):
    backend = f'http://127.0.0.1:{api_port}'
    origin_url = os.getenv('FIRSTFAIL_ORIGIN','')
    if origin_url and not re.fullmatch(r'https://[A-Za-z0-9.-]+', origin_url):
        raise ValueError('FIRSTFAIL_ORIGIN must be an HTTPS origin without a trailing slash.')
    hosts = [urlsplit(origin_url).hostname] if origin_url else ['localhost','127.0.0.1']

    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=hosts)

    @app.middleware('http')
    async def local_only(request: Request, call_next):
        origin = request.headers.get('origin')
        if origin_url and request.method not in ('GET','HEAD') and origin!=origin_url:
            return Response(status_code=403)
        if origin and origin != (origin_url or 'http://' + request.headers['host']):
            return Response(status_code=403)
        response = await call_next(request)
        response.headers['Referrer-Policy'] = 'no-referrer'
        response.headers['Permissions-Policy'] = 'camera=(), microphone=(), geolocation=()'
        if origin_url:
            response.headers['Strict-Transport-Security'] = 'max-age=31536000'
        response.headers['X-Content-Type-Options'] = 'nosniff'
        response.headers['Content-Security-Policy'] = (
            "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; "
            "object-src 'none'; frame-ancestors 'none'; base-uri 'none'")
        if not request.url.path.startswith('/assets/'):
            response.headers['Cache-Control'] = 'no-store'
        return response

    @app.get('/')
    def home():
        return FileResponse(DIST / 'index.html')

    @app.get('/config')
    def config():
        return {'docs': '' if origin_url else backend + '/docs', 'port': api_port}

    @app.api_route('/api/{path:path}', methods=['GET', 'POST', 'PUT'])
    async def forward(path: str, request: Request):
        if origin_url and (path == 'runner/tests' or re.fullmatch(CYCLE + '/run',path)):
            raise HTTPException(403,'Built-in development suites are disabled on the hosted site.')
        if not any(re.fullmatch(rule, path) for rule in ROUTES[request.method]):
            raise HTTPException(404, 'Unknown dashboard route.')
        if request.method != 'GET' and request.headers.get('content-type', '').split(';')[0] != 'application/json':
            raise HTTPException(415, 'Expected JSON.')
        if request.method=='GET' and request.headers.get('content-length','0')!='0':
            raise HTTPException(400,'GET bodies are not supported.')
        body = bytearray()
        async for chunk in request.stream():
            body.extend(chunk)
            if len(body) > (6_800_000 if path == 'imports' else 4_100_000 if path == 'uploads' else 8192 if path.startswith(('auth/','github/')) else 1_000_000):
                raise HTTPException(413, 'Request too large.')
        try:
            # A shared client cookie jar would mix users across browser sessions.
            async with httpx.AsyncClient(base_url=backend, transport=transport, trust_env=False,
                                         timeout=230, follow_redirects=False) as client:
                token = request.cookies.get('ff_session', '')
                if re.fullmatch(r'[A-Za-z0-9_-]{43}', token):
                    client.cookies.set('ff_session', token)
                result = await client.request(request.method, '/' + path,
                    params=list(request.query_params.multi_items()), content=bytes(body),
                    headers={'Content-Type': 'application/json'})
        except httpx.RequestError as exc:
            raise HTTPException(502, f'Cannot reach FirstFail on port {api_port}. Check the Phase 7 terminal.') from exc
        if 'application/json' not in result.headers.get('content-type', ''):
            raise HTTPException(502, 'Unexpected API response. Check the Phase 7 port.')
        response = Response(content=result.content, status_code=result.status_code, media_type='application/json')
        if 'set-cookie' in result.headers:
            response.headers['set-cookie'] = result.headers['set-cookie']
        return response

    app.mount('/assets', StaticFiles(directory=DIST / 'assets'), name='assets')
    return app


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port', type=int, default=5173)
    parser.add_argument('--api-port', type=int, default=8000)
    args = parser.parse_args()
    if not all(1 <= port <= 65535 for port in [args.port, args.api_port]) or args.port == args.api_port:
        parser.error('Use distinct dashboard and API ports between 1 and 65535.')
    print(f'Open http://127.0.0.1:{args.port} in your browser. Keep the Phase 7 server running.', flush=True)
    uvicorn.run(create_app(args.api_port), host='127.0.0.1', port=args.port)
