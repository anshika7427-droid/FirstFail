from fastapi import FastAPI
app = FastAPI()
from fastapi import Request, Response
from vercel.queue import accept_and_handle
import worker


@app.post('/{path:path}')
async def queue_delivery(request: Request):
    if (request.headers.get('ce-type') != 'com.vercel.queue.v2beta' or
            request.headers.get('ce-vqsqueuename') != 'firstfail-push'):
        return Response(status_code=403)
    worker.register(request.headers['ce-vqsconsumergroup'])
    await accept_and_handle(await request.body(), dict(request.headers))
    return Response(status_code=204)


