from fastapi import FastAPI
from fastapi.responses import JSONResponse
from redis.exceptions import RedisError
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from .auth import router
from .audit import router as audit_router
from .db import engine
from .flow_admin import router as flow_admin_router
from .live import redis, router as live_router
from .notices import router as notices_router
from .workflow import router as workflow_router
from .user_admin import router as user_router

app = FastAPI(title="Workflow de alquiler de sonido")
app.include_router(router)
app.include_router(workflow_router)
app.include_router(flow_admin_router)
app.include_router(live_router)
app.include_router(audit_router)
app.include_router(notices_router)
app.include_router(user_router)


@app.get("/health")
def health():
    try:
        with engine.connect() as connection:
            connection.execute(text("select 1"))
        database_ok = True
    except SQLAlchemyError:
        database_ok = False
    try:
        redis_ok = bool(redis.ping())
    except RedisError:
        redis_ok = False

    ready = database_ok and redis_ok
    return JSONResponse(
        {"postgres": database_ok, "redis": redis_ok},
        status_code=200 if ready else 503,
    )

