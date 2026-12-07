"""The API's connection to the simulation queue as a consumer, for remote workers.

A remote worker reaches the queue only through the API. The API claims, heart-
beats and finishes jobs on the worker's behalf as the worker role, from a pool
of its own: the producer role that serves every other route cannot consume, and
keeping it that way keeps a bug in a public route from leasing jobs.

The broker is off when `COMPUTE_WORKER_PASSWORD` is unset, and the remote job
routes then answer 503.
"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import cast

import asyncpg
from rqueue import Queue

from api.core import db
from api.core.errors import TransientInfraError
from api.core.settings import (
    COMPUTE_QUEUE,
    COMPUTE_QUEUE_SCHEMA,
    COMPUTE_WORKER_PASSWORD,
    COMPUTE_WORKER_ROLE,
)
from api.core.tasks import register_tasks

__all__ = ["Broker", "close_broker", "get_broker", "open_broker"]

# Each request holds a connection for one statement or transaction; a claim's
# long poll sleeps between attempts without one.
_POOL_MAX_SIZE = 4


class Broker:
    """The worker-role pool and the queue bound to it."""

    def __init__(self, pool: asyncpg.Pool) -> None:
        self.pool = pool
        self.queue = register_tasks(
            Queue(pool, name=COMPUTE_QUEUE, schema=COMPUTE_QUEUE_SCHEMA)
        )

    @asynccontextmanager
    async def acquire(self) -> AsyncIterator[asyncpg.Connection]:
        """Borrow a worker-role connection for one statement or transaction."""
        try:
            connection = await self.pool.acquire()
        except Exception as e:
            if not db.is_transient(e):
                raise
            raise TransientInfraError("database unavailable") from e
        try:
            yield cast("asyncpg.Connection", connection)
        finally:
            await self.pool.release(connection)


_broker: Broker | None = None


async def open_broker(dsn: str | None = None) -> Broker | None:
    """Open the broker, or return None when no worker credential is set.

    `dsn` overrides the worker role's DSN, for tests.
    """
    global _broker
    if _broker is not None:
        return _broker
    if dsn is None:
        if not COMPUTE_WORKER_PASSWORD:
            return None
        dsn = db.runtime_dsn(COMPUTE_WORKER_ROLE, COMPUTE_WORKER_PASSWORD)
    pool = await asyncpg.create_pool(
        dsn, min_size=0, max_size=_POOL_MAX_SIZE, timeout=db.CONNECT_TIMEOUT
    )
    _broker = Broker(pool)
    return _broker


async def close_broker() -> None:
    global _broker
    if _broker is not None:
        await _broker.pool.close()
        _broker = None


def get_broker() -> Broker | None:
    return _broker
