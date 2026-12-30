"""FastAPI endpoints. Keep this development service on the local machine."""
import os
from contextlib import asynccontextmanager
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, Path, Query, Request
from starlette.middleware.trustedhost import TrustedHostMiddleware
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, RedirectResponse
from sqlalchemy import select, text, func
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from . import service as svc, runner, accounts, imports, limits, identity
from typing import Literal
from .database import Base, Cycle, Project, Result, engine_for, transaction
from .schemas import ProjectIn, PlanIn, ResultsIn, Summary, Detail, PlanOut

ProjectKey = Annotated[str, Path(pattern=r'^[a-z0-9][a-z0-9_-]{0,63}$', examples=['shop'])]
Number = Annotated[int, Path(ge=1, le=2147483647, examples=[6])]
Limit = Annotated[int, Query(ge=1, le=100)]
Offset = Annotated[int, Query(ge=0, le=2147483647)]


def create_app(database_url=None):
    engine = engine_for(database_url)

    cloud = bool(os.getenv('FIRSTFAIL_VERCEL'))
    if cloud:
        with engine.begin() as conn:
            conn.execute(text('SELECT pg_advisory_xact_lock(1683007)'))
            Base.metadata.create_all(conn)

    @asynccontextmanager
    async def lifespan(_app):
        if cloud:
            yield
            return
        try:
            Base.metadata.create_all(engine)
            stop = imports.monitor(engine)
            try:
                yield
            finally:
                stop.set()
        finally:
            engine.dispose()

    app = FastAPI(title='FirstFail', version='0.7.0', lifespan=lifespan,
                  description='Local test planner. Create a project, record completed cycles, '
                              'then submit only the next test names for ranking. '
                              'Use any for the first failure or change for a failure after a pass. '
                              'Durations are positive whole milliseconds.',
                  swagger_ui_parameters={'defaultModelsExpandDepth': -1})

    app.add_middleware(TrustedHostMiddleware,allowed_hosts=['firstfail.vercel.app'] if cloud else ['127.0.0.1','localhost','testserver'])

    @app.exception_handler(RequestValidationError)
    async def invalid(_request, exc):
        # Never echo credentials or uploaded archives in validation responses.
        return JSONResponse(status_code=422,content={'detail': [
            {'msg':str(e['msg'])[:200]} for e in exc.errors()[:5]]})

    @app.exception_handler(IntegrityError)
    async def conflict(_request: Request, _error: IntegrityError):
        return JSONResponse(status_code=409, content={'detail': 'Record already exists or conflicts with history.'})

    @app.exception_handler(SQLAlchemyError)
    async def unavailable(_request: Request, _error: SQLAlchemyError):
        return JSONResponse(status_code=503, content={'detail': 'Database operation failed.'})

    @app.get('/', include_in_schema=False)
    def index():
        return RedirectResponse('/docs')

    @app.get('/health', tags=['Service'])
    def health():
        """Check the configured database connection."""
        with transaction(engine) as db:
            db.execute(text('SELECT 1'))
        return {'status': 'ok', 'database': engine.dialect.name, 'strategy': svc.STRATEGY}

    @app.middleware('http')
    async def browser_origin(request: Request, call_next):
        path = request.url.path.removeprefix('/api') if cloud else request.url.path
        if limits.hosted() and (path in ('/runner/tests','/docs','/openapi.json','/redoc')
                                or request.url.path.rstrip('/').endswith('/run') and '/cycles/' in request.url.path):
            return JSONResponse({'detail':'Development endpoints disabled.'},status_code=403)
        origin = request.headers.get('origin')
        if origin and origin != (os.environ['FIRSTFAIL_ORIGIN'] if limits.hosted() else 'http://' + request.headers['host']):
            return JSONResponse({'detail': 'Invalid origin.'}, status_code=403)
        if cloud and request.method not in ('GET','HEAD'):
            if request.headers.get('content-type','').partition(';')[0].strip().lower() != 'application/json':
                return JSONResponse({'detail':'Expected JSON.'},status_code=415)
            cap = 4300000 if path in ('/uploads','/imports') or path.startswith('/hooks/') else 500000
            if path.startswith('/auth/') or path == '/github/verify':
                cap = 8192
            size = request.headers.get('content-length','')
            if (size.isdecimal() and int(size)>cap) or len(await request.body())>cap:
                return JSONResponse({'detail':'Request too large.'},status_code=413)
        response = await call_next(request)
        response.headers['Cache-Control'] = 'no-store'
        return response

    app.state.engine = engine
    current = accounts.install(app, engine)
    identity.install(app, engine, current)
    imports.install(app, engine, current)

    @app.get('/runner/tests')
    def available(user=Depends(current)):
        if limits.hosted():
            raise HTTPException(403)
        return runner.execute()

    @app.post('/projects', status_code=201, response_model=ProjectIn, tags=['Projects'])
    def create_project(body: ProjectIn, user=Depends(current)):
        """Use a unique lowercase identifier for a test suite."""
        with transaction(engine, write=True) as db:
            if db.get(Project, body.slug):
                raise HTTPException(409, 'Project already exists.')
            limits.project_slot(db,user)
            db.add(Project(slug=body.slug))
            db.flush()
            db.add(accounts.Owner(slug=body.slug, username=user))
        return body

    @app.get('/projects', response_model=list[ProjectIn], tags=['Projects'])
    def projects(limit: Limit = 50, offset: Offset = 0, user=Depends(current)):
        with transaction(engine) as db:
            slugs = db.scalars(select(Project.slug).join(accounts.Owner).where(
                accounts.Owner.username == user).order_by(Project.slug).limit(limit).offset(offset))
            return [{'slug': slug} for slug in slugs]

    path = '/projects/{slug}'

    @app.post(path + '/plans', response_model=PlanOut, tags=['Scheduling'])
    def plan(slug: ProjectKey, body: PlanIn, user=Depends(current)):
        """Save a queue before execution. Repeat the same request to get the saved queue."""
        with transaction(engine, write=True) as db:
            return svc.plan(db, slug, body)

    @app.put(path + '/cycles/{cycle}/results', response_model=Detail, tags=['Scheduling'])
    def results(slug: ProjectKey, cycle: Number, body: ResultsIn, user=Depends(current)):
        """Submit the complete first-attempt batch. Also accepts historical cycles in time order."""
        with transaction(engine, write=True) as db:
            return svc.complete(db, slug, cycle, body)

    @app.post(path + '/cycles/{cycle}/cancel', response_model=Summary, tags=['Scheduling'])
    def cancel(slug: ProjectKey, cycle: Number, user=Depends(current)):
        """Close an abandoned plan. Its number stays reserved and it adds no results."""
        with transaction(engine, write=True) as db:
            return svc.cancel(db, slug, cycle)

    @app.get(path + '/trends', tags=['History'])
    def trends(slug: ProjectKey, user=Depends(current)):
        with transaction(engine) as db:
            svc.project(db, slug)
            query = select(Result.cycle, func.count().label('tests'),
                           func.sum(Result.verdict).label('failed'),
                           func.sum(Result.duration_ms).label('runtime')).where(
                Result.project == slug).group_by(Result.cycle).order_by(Result.cycle.desc()).limit(10)
            return [dict(row) for row in db.execute(query).mappings()][::-1]

    @app.get(path + '/cycles', response_model=list[Summary], tags=['History'])
    def history(slug: ProjectKey, limit: Limit = 50, offset: Offset = 0, user=Depends(current)):
        """List newest cycles first."""
        with transaction(engine) as db:
            svc.project(db, slug)
            rows = db.scalars(select(Cycle).where(Cycle.project == slug)
                              .order_by(Cycle.number.desc()).limit(limit).offset(offset))
            return [svc.summary(row) for row in rows]

    @app.get(path + '/cycles/{cycle}', response_model=Detail, tags=['History'])
    def cycle_details(slug: ProjectKey, cycle: Number, user=Depends(current)):
        """Inspect snapshots, results and serial replay metrics."""
        with transaction(engine) as db:
            return svc.detail(db, svc.cycle_record(db, slug, cycle))

    @app.post(path + '/cycles/{cycle}/run', response_model=Detail)
    def run(slug: ProjectKey, cycle: Number, mode: Literal['any', 'change'] = 'any',
            user=Depends(current)):
        if limits.hosted():
            raise HTTPException(403)
        with transaction(engine) as db:
            row = svc.cycle_record(db, slug, cycle)
            if row.status != 'planned' or mode not in row.plans:
                raise HTTPException(409, 'Select an open queue.')
            names = [item['name'] for item in row.plans[mode]]
        batch = ResultsIn(results=runner.execute(names))
        with transaction(engine, write=True) as db:
            return svc.complete(db, slug, cycle, batch)

    return app
