import logging
import os
from time import monotonic

from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse
from redis import Redis
from redis.asyncio import Redis as AsyncRedis
from redis.exceptions import RedisError
from starlette.concurrency import run_in_threadpool

from .auth import Token, require_user
from .db import SessionLocal

router = APIRouter(tags=["Workflow"])
logger = logging.getLogger(__name__)
redis_url = os.getenv("REDIS_URL", "redis://localhost:6379/0")
redis = Redis.from_url(redis_url, socket_connect_timeout=2, socket_timeout=2)
subscriber = AsyncRedis.from_url(redis_url, socket_connect_timeout=2, socket_timeout=2)
event = "event: cambio\ndata: {}\n\n"


def user_channel(user_id: int) -> str:
    return f"workflow:usuario:{user_id}"


def role_channel(role: str) -> str:
    return f"workflow:rol:{role}"


def announce(user_ids: set[int], roles: set[str]):
    channels = {user_channel(user_id) for user_id in user_ids}
    channels.update(role_channel(role) for role in roles if role != "cliente")
    try:
        with redis.pipeline(transaction=False) as pipeline:
            for channel in channels:
                pipeline.publish(channel, "cambio")
            pipeline.execute()
    except RedisError:
        logger.warning("Redis no pudo notificar un cambio de bandeja")


def flow_changed(*roles: str):
    try:
        with redis.pipeline(transaction=False) as pipeline:
            for role in set(roles):
                pipeline.publish(f"workflow:flujos:{role}", "cambio")
            pipeline.execute()
    except RedisError:
        logger.warning("Redis no pudo notificar un cambio de catálogo")


def authenticated(token: str | None):
    with SessionLocal() as db:
        user = require_user(db, token)
        return user.id, user.rol


@router.get("/eventos")
def events(token: Token = None):
    user_id, role = authenticated(token)
    channels = [user_channel(user_id), f"workflow:flujos:{role}"]
    if role != "cliente":
        channels.append(role_channel(role))

    async def stream():
        try:
            async with subscriber.pubsub() as subscription:
                await subscription.subscribe(*channels)
                # Wait for all subscription confirmations before asking the browser
                # to reconcile, so changes between fetch and subscribe are covered.
                for _ in channels:
                    reply = await subscription.get_message(timeout=2)
                    if not reply or reply["type"] != "subscribe":
                        return
                yield "retry: 3000\n" + event
                deadline = monotonic() + 12
                while True:
                    message = await subscription.get_message(ignore_subscribe_messages=True, timeout=1)
                    if monotonic() >= deadline:
                        if await run_in_threadpool(authenticated, token) != (user_id, role):
                            yield "event: sesion\ndata: {}\n\n"
                            return
                        yield ": conectado\n\n"
                        deadline = monotonic() + 12
                    if message and message["type"] == "message":
                        yield event
        except HTTPException:
            yield "event: sesion\ndata: {}\n\n"
        except RedisError:
            yield "retry: 5000\n\n"

    return StreamingResponse(stream(), media_type="text/event-stream", headers={
        "Cache-Control": "no-store, no-transform", "X-Accel-Buffering": "no",
    })

