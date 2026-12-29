import asyncio
from vercel.queue import subscribe
from functools import lru_cache


async def handle_push(message):
    from api.server import backend
    from firstfail_api.hooks import process
    from firstfail_api.credentials import vault
    uid = vault().decrypt(message['proof'].encode(), ttl=86400).decode()
    await asyncio.to_thread(process, backend.state.engine, uid)


@lru_cache(maxsize=4)
def register(group):
    # Explicit Vercel triggers assign their own group instead of the SDK default.
    return subscribe(topic='firstfail-push', consumer_group=group,
                     retry_after=30, max_attempts=24)(handle_push)
