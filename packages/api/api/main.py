import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import uvicorn
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from rqueue import LeaseLost

from api import __version__
from api.core import db
from api.core.broker import close_broker, open_broker
from api.core.model_assets import require_model_assets
from api.core.queue import build_queue
from api.core.settings import (
    ALLOWED_ORIGINS,
    API_HOST,
    API_PORT,
    COMPUTE_PRODUCER_PASSWORD,
    COMPUTE_PRODUCER_ROLE,
    LOG_LEVEL,
    api_pool_size,
)
from api.core.tasks import register_tasks
from api.remote_job_routes import lease_lost
from api.remote_job_routes import router as remote_job_router
from api.routes import get_calculator, ops_router, router
from api.worker_routes import admin_router, worker_router

# `basicConfig` logs to stderr, which container runtimes collect.
logging.basicConfig(
    level=LOG_LEVEL,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    get_calculator()
    min_size, max_size = api_pool_size()
    pool = await db.open_pool(
        min_size=min_size,
        max_size=max_size,
        dsn=db.runtime_dsn(COMPUTE_PRODUCER_ROLE, COMPUTE_PRODUCER_PASSWORD),
    )
    register_tasks(build_queue(pool))
    if await open_broker() is None:
        logger.info("COMPUTE_WORKER_PASSWORD is unset; remote workers are off")
    logger.info("TSDHN API ready")
    try:
        yield
    finally:
        await close_broker()
        await db.close_pool()


def create_app() -> FastAPI:
    app = FastAPI(
        title="TSDHN API",
        version=__version__,
        docs_url="/api-docs",
        redoc_url=None,
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=ALLOWED_ORIGINS,
        allow_credentials=True,
        allow_methods=["GET", "POST"],
        allow_headers=["Authorization", "Content-Type"],
    )

    app.include_router(ops_router)
    app.include_router(router)
    app.include_router(admin_router)
    app.include_router(worker_router)
    app.include_router(remote_job_router)
    app.add_exception_handler(LeaseLost, lease_lost)
    return app


app = create_app()


def start_app() -> None:
    require_model_assets()
    uvicorn.run(
        app,
        host=API_HOST,
        port=API_PORT,
        log_level=LOG_LEVEL.lower(),
    )


if __name__ == "__main__":
    start_app()
