import asyncio
from vercel.queue import subscribe


@subscribe(topic="firstfail-push", retry_after=30, max_concurrency=1, max_attempts=24)
async def handle_push(message):
    from api.server import backend
    from firstfail_api.hooks import process
    await asyncio.to_thread(process, backend.state.engine, message['uid'])
