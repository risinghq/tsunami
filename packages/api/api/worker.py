import asyncio
import contextlib
import functools
import logging
import os
import signal
import socket
from collections.abc import AsyncIterator, Callable, Coroutine
from contextlib import AsyncExitStack, asynccontextmanager
from datetime import timedelta
from typing import Any

import asyncpg
import numba
from rqueue import Admin, Worker

from api import remote_worker
from api.core import db
from api.core.model_assets import require_model_assets
from api.core.queue import build_queue
from api.core.settings import (
    COMPUTE_PURGER_PASSWORD,
    COMPUTE_PURGER_ROLE,
    COMPUTE_QUEUE,
    COMPUTE_QUEUE_SCHEMA,
    COMPUTE_WORKER_PASSWORD,
    COMPUTE_WORKER_ROLE,
    ENROLLMENT_CODE,
    JOBS_DIR,
    LOG_LEVEL,
    NUMBA_THREADS,
    OUTPUT_RETENTION_DAYS,
    RETENTION_ENABLED,
    WORKER_API_URL,
    WORKER_CONCURRENCY,
    WORKER_CREDENTIAL_FILE,
    WORKER_HEARTBEAT_FILE,
    WORKER_ID,
    WORKER_LEASE_SECONDS,
    WORKER_MODE,
    WORKER_NAME,
    worker_pool_size,
)
from api.core.tasks import (
    ensure_output_bucket,
    register_tasks,
    run_heartbeat,
    run_periodic_expiry,
    run_periodic_purge,
    run_periodic_reconcile,
    run_periodic_sweep,
)

logging.basicConfig(
    level=LOG_LEVEL,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)


def worker_id() -> str:
    """Name this worker so its heartbeats and leases are attributable."""
    if WORKER_ID:
        return WORKER_ID
    # rqueue restricts a worker id to letters, digits, '_', '.', ':' and '-'.
    host = "".join(
        c if c.isalnum() or c in "_.-" else "-" for c in socket.gethostname()
    )
    return f"tsdhn-worker-{host or 'unknown'}-{os.getpid()}"[:128]


@asynccontextmanager
async def purge_pool() -> AsyncIterator[asyncpg.Pool]:
    """Yield the retention pool, credentialed as the purger role.

    The worker role cannot delete queue jobs, and the owner must not be used.
    """
    # Retention is hourly, so one lazy connection is enough.
    pool = await asyncpg.create_pool(
        db.runtime_dsn(COMPUTE_PURGER_ROLE, COMPUTE_PURGER_PASSWORD),
        min_size=0,
        max_size=1,
        timeout=db.CONNECT_TIMEOUT,
    )
    try:
        yield pool
    finally:
        await pool.close()


class DatabaseUnreachable(Exception):
    """The worker could not open a connection to the queue database."""


async def open_worker_pool() -> asyncpg.Pool:
    """Open the worker role's pool, naming the address when it cannot be reached.

    On a worker host the usual cause is the network between the hosts, and a
    connect traceback names neither the address nor the port. The probe query
    makes the check hold when the pool's minimum size is zero and it opens no
    connection of its own.
    """
    min_size, max_size = worker_pool_size()
    dsn = db.runtime_dsn(COMPUTE_WORKER_ROLE, COMPUTE_WORKER_PASSWORD)
    try:
        pool = await db.open_pool(min_size=min_size, max_size=max_size, dsn=dsn)
        await pool.fetchval("SELECT 1")
        return pool
    except Exception as error:
        await db.close_pool()
        if not db.is_unreachable(error):
            raise
        reason = str(error) or f"no answer within {db.CONNECT_TIMEOUT} s"
        raise DatabaseUnreachable(
            f"cannot reach the database at {db.server_address(dsn)} ({reason}). "
            "On a worker host, check that the main host publishes Postgres on "
            "TSDHN_PRIVATE_ADDR and that the private network lets this host "
            "open that port."
        ) from None


def build_worker(pool: asyncpg.Pool) -> Worker:
    """Serve the simulation queue on `pool` with this host's settings.

    rqueue's shutdown does not wait for the kernel thread, which runs for the
    length of a simulation; `main()` ends the process instead.
    """
    return Worker(
        register_tasks(build_queue(pool)),
        worker_id=worker_id(),
        concurrency=WORKER_CONCURRENCY,
        lease_duration=WORKER_LEASE_SECONDS,
    )


async def run() -> None:
    pool = await open_worker_pool()
    try:
        worker = build_worker(pool)

        loop = asyncio.get_running_loop()
        for received in (signal.SIGTERM, signal.SIGINT):
            # A simulation outlasts rqueue's shutdown timeout, so it is
            # cancelled and the next worker resumes from the checkpoints.
            loop.add_signal_handler(received, worker.stop)

        await ensure_output_bucket()
        stop_maintenance = asyncio.Event()
        logger.info("simulation worker serving queue %s", COMPUTE_QUEUE)
        async with AsyncExitStack() as stack:
            maintenance = [
                asyncio.create_task(run_periodic_sweep(stop_maintenance)),
                asyncio.create_task(run_periodic_reconcile(stop_maintenance)),
            ]
            if RETENTION_ENABLED:
                retention_pool = await stack.enter_async_context(purge_pool())
                maintenance.append(
                    asyncio.create_task(
                        run_periodic_purge(
                            Admin(retention_pool, schema=COMPUTE_QUEUE_SCHEMA),
                            stop_maintenance,
                            compute_pool=pool,
                        )
                    )
                )
                if OUTPUT_RETENTION_DAYS > 0:
                    maintenance.append(
                        asyncio.create_task(
                            run_periodic_expiry(
                                stop_maintenance,
                                retention=timedelta(days=OUTPUT_RETENTION_DAYS),
                            )
                        )
                    )
            else:
                logger.info("retention passes are off on this worker")
            if WORKER_HEARTBEAT_FILE is not None:
                maintenance.append(
                    asyncio.create_task(
                        run_heartbeat(WORKER_HEARTBEAT_FILE, pool, stop_maintenance)
                    )
                )
            try:
                await worker.run()
            finally:
                stop_maintenance.set()
                for task in maintenance:
                    task.cancel()
                await asyncio.gather(*maintenance, return_exceptions=True)
    finally:
        await db.close_pool()


class ConfigurationError(Exception):
    """The worker's settings cannot start it."""


async def run_remote(api_url: str) -> None:
    """Run jobs through the worker routes at `api_url` until cancelled."""
    async with remote_worker.open_client(api_url) as http:
        serving = asyncio.create_task(
            remote_worker.serve(
                http,
                credential_file=WORKER_CREDENTIAL_FILE,
                enrollment_code=ENROLLMENT_CODE,
                name=WORKER_NAME or remote_worker.default_name(),
                jobs_dir=JOBS_DIR,
                concurrency=WORKER_CONCURRENCY,
                heartbeat_file=WORKER_HEARTBEAT_FILE,
            )
        )
        loop = asyncio.get_running_loop()
        for received in (signal.SIGTERM, signal.SIGINT):
            # A running simulation's lease lapses and another worker resumes it.
            loop.add_signal_handler(received, serving.cancel)
        with contextlib.suppress(asyncio.CancelledError):
            await serving


def entry_for(mode: str, api_url: str) -> Callable[[], Coroutine[Any, Any, None]]:
    """The worker loop for `mode`, refused before it starts if its settings cannot work."""
    if mode == "direct":
        return run
    if mode != "remote":
        raise ConfigurationError(
            f"TSDHN_WORKER_MODE is {mode!r}; use 'direct' or 'remote'"
        )
    if not api_url:
        raise ConfigurationError(
            "TSDHN_WORKER_MODE=remote needs TSDHN_WORKER_API_URL, the base URL of "
            "the worker routes"
        )
    return functools.partial(run_remote, api_url)


def main() -> None:  # pragma: no cover
    require_model_assets()
    if NUMBA_THREADS is not None:
        numba.set_num_threads(NUMBA_THREADS)
        logger.info(
            "numba parallel-region thread count capped to %d (TSDHN_NUMBA_THREADS)",
            NUMBA_THREADS,
        )

    code = 0
    try:
        asyncio.run(entry_for(WORKER_MODE, WORKER_API_URL)())
    except (
        ConfigurationError,
        DatabaseUnreachable,
        remote_worker.EnrollmentRefused,
        remote_worker.WorkerRevoked,
    ) as error:
        logger.error("%s", error)
        code = 1

    # An abandoned kernel thread may still run, and CPython would join it on a
    # normal exit. Its writes are fenced, so exit without waiting.
    logging.shutdown()
    os._exit(code)


if __name__ == "__main__":  # pragma: no cover
    main()
