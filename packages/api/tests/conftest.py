"""Shared fixtures for API database tests."""

from __future__ import annotations

import os
import uuid
from collections.abc import AsyncIterator, Callable, Iterator
from dataclasses import replace
from typing import Any

import httpx2
import psycopg
import pytest
import pytest_asyncio
from memory_bucket import Bucket
from pgjob import Queue, migrations
from pgjob.admin import Admin
from pgjob.roles import revoke_role
from queue_roles import ROLE_PASSWORD, Roles
from remote_api import IMMEDIATE, TOKEN

from api import migrate, queue_grants, remote_job_routes, routes
from api.core import broker, db
from api.core.queue import build_queue, set_queue
from api.core.settings import COMPUTE_QUEUE_SCHEMA
from api.core.storage import OutputStore
from api.core.tasks import register_tasks
from api.main import app
from scripts.database import create_database, drop_database

LOCAL_DATABASE_URL = (
    "postgresql://tsdhn:tsdhn@127.0.0.1:"
    f"{os.environ.get('TSDHN_PG_PORT', '5432')}/tsdhn"
)


@pytest.fixture
def isolated_database() -> Iterator[str]:
    """Yield a fresh compute database and remove it after the test."""
    database_name = f"tsdhn_test_{uuid.uuid4().hex}"
    try:
        target = create_database(LOCAL_DATABASE_URL, database_name)
    except psycopg.OperationalError as error:
        pytest.exit(
            f"PostgreSQL is not reachable at {LOCAL_DATABASE_URL} ({error}). "
            "Run `mise run db:start` or `mise run test:integration` first.",
            returncode=1,
        )

    try:
        with psycopg.connect(target.database_url) as connection:
            migrate.install_compute_schema(connection)
        yield target.database_url
    finally:
        drop_database(LOCAL_DATABASE_URL, database_name)


@pytest_asyncio.fixture
async def queue(
    isolated_database: str, monkeypatch: pytest.MonkeyPatch
) -> AsyncIterator[Queue]:
    """Point the process-wide pool and queue at a disposable database.

    Both schemas are applied the way a deployment applies them: the compute
    schema by `isolated_database`, the queue schema by pgjob's own migration
    runner. Neither is ever created implicitly at import or worker startup.
    """
    monkeypatch.setattr(db, "COMPUTE_DATABASE_URL", isolated_database)
    pool = await db.open_pool(min_size=1, max_size=6, dsn=db.COMPUTE_DATABASE_URL)
    async with pool.acquire() as connection:
        await migrations.migrate(connection, schema=COMPUTE_QUEUE_SCHEMA)
    try:
        yield register_tasks(build_queue(pool))
    finally:
        set_queue(None)
        await db.close_pool()


@pytest.fixture
def bucket() -> Bucket:
    return Bucket()


@pytest.fixture
def store(bucket: Bucket) -> OutputStore:
    store = OutputStore.__new__(OutputStore)
    store.bucket = "tsdhn-results"
    store._client = bucket  # type: ignore[assignment]
    store._download_signer = bucket  # type: ignore[assignment]
    return store


@pytest_asyncio.fixture
async def roles(
    queue: Queue, isolated_database: str, monkeypatch: pytest.MonkeyPatch
) -> AsyncIterator[Roles]:
    """Provision the three roles the way `tsdhn-queue-grants` does."""
    provisioned = Roles(isolated_database, uuid.uuid4().hex[:12])
    monkeypatch.setattr(queue_grants, "COMPUTE_PRODUCER_ROLE", provisioned.producer)
    monkeypatch.setattr(queue_grants, "COMPUTE_WORKER_ROLE", provisioned.worker)
    monkeypatch.setattr(queue_grants, "COMPUTE_PURGER_ROLE", provisioned.purger)
    for setting in (
        "COMPUTE_PRODUCER_PASSWORD",
        "COMPUTE_WORKER_PASSWORD",
        "COMPUTE_PURGER_PASSWORD",
    ):
        monkeypatch.setattr(queue_grants, setting, ROLE_PASSWORD)

    async with db.acquire() as connection:
        await queue_grants.provision_queue_roles(connection)
    try:
        yield provisioned
    finally:
        async with db.acquire() as connection:
            for role in provisioned.all:
                await revoke_role(
                    connection, role=role, schema=COMPUTE_QUEUE_SCHEMA, drop=True
                )


UseTiming = Callable[..., None]


@pytest_asyncio.fixture
async def client(
    queue: Queue,
    roles: Roles,
    store: OutputStore,
    bucket: Bucket,
    monkeypatch: pytest.MonkeyPatch,
) -> AsyncIterator[httpx2.AsyncClient]:
    """The API on the test database, its broker connected as the worker role.

    Presigned URLs reach the in-memory bucket, so uploads and downloads go
    through the store the API reads.
    """
    monkeypatch.setenv("COMPUTE_API_TOKEN", TOKEN)
    monkeypatch.setattr(remote_job_routes, "output_store", store)
    monkeypatch.setattr(routes, "output_store", store)
    app.dependency_overrides[remote_job_routes.timing] = lambda: IMMEDIATE
    await broker.open_broker(roles.url(roles.worker))
    try:
        async with httpx2.AsyncClient(
            transport=httpx2.ASGITransport(app=app),
            mounts={"https://storage.test": httpx2.MockTransport(bucket.serve)},
            base_url="http://api",
        ) as http:
            yield http
    finally:
        await broker.close_broker()
        app.dependency_overrides.clear()


@pytest.fixture
def use_timing() -> UseTiming:
    """Set the worker routes' timing for the calls that follow."""

    def use(**changes: Any) -> None:
        timing = replace(IMMEDIATE, **changes)
        app.dependency_overrides[remote_job_routes.timing] = lambda: timing

    return use


@pytest.fixture
def admin(queue: Queue) -> Admin:
    """The queue as an operator sees it."""
    return Admin(db.get_pool(), schema=COMPUTE_QUEUE_SCHEMA)
