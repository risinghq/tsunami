"""The simulation worker's process: settings, signals and exit code.

The worker holds no database or storage credentials. It claims jobs from the
site's worker routes with its own token and PUTs outputs to presigned URLs.
"""

import asyncio
import contextlib
import logging
import os
import signal

import numba

from tsdhn_services.worker.credential import EnrollmentRefused
from tsdhn_services.worker.loop import serve
from tsdhn_services.worker.model_assets import require_model_assets
from tsdhn_services.worker.settings import (
    ENROLLMENT_CODE,
    EXIT_ON_UPDATE,
    JOBS_DIR,
    LOG_LEVEL,
    NUMBA_THREADS,
    REVISION,
    WORKER_API_URL,
    WORKER_CONCURRENCY,
    WORKER_CREDENTIAL_FILE,
    WORKER_HEARTBEAT_FILE,
    WORKER_KINDS,
    WORKER_NAME,
)
from tsdhn_services.worker.site import WorkerRevoked, open_client

logging.basicConfig(
    level=LOG_LEVEL,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)


class ConfigurationError(Exception):
    """The worker's settings cannot start it."""


async def run(api_url: str) -> None:
    """Run jobs through the worker routes at `api_url` until cancelled or due an update."""
    if not api_url:
        raise ConfigurationError(
            "TSDHN_WORKER_API_URL is empty; set it to the base URL of the site's "
            "worker routes"
        )
    async with open_client(api_url) as http:
        serving = asyncio.create_task(
            serve(
                http,
                credential_file=WORKER_CREDENTIAL_FILE,
                enrollment_code=ENROLLMENT_CODE,
                name=WORKER_NAME,
                revision=REVISION,
                kinds=WORKER_KINDS,
                jobs_dir=JOBS_DIR,
                concurrency=WORKER_CONCURRENCY,
                heartbeat_file=WORKER_HEARTBEAT_FILE,
                exit_on_update=EXIT_ON_UPDATE,
            )
        )
        loop = asyncio.get_running_loop()
        for received in (signal.SIGTERM, signal.SIGINT):
            # `run_job` releases a running simulation, and the next worker resumes it.
            loop.add_signal_handler(received, serving.cancel)
        with contextlib.suppress(asyncio.CancelledError):
            await serving


def main() -> None:
    require_model_assets(floods="flood" in WORKER_KINDS)
    if NUMBA_THREADS is not None:
        numba.set_num_threads(NUMBA_THREADS)
        logger.info(
            "numba parallel-region thread count capped to %d (TSDHN_NUMBA_THREADS)",
            NUMBA_THREADS,
        )

    code = 0
    try:
        asyncio.run(run(WORKER_API_URL))
    except (ConfigurationError, EnrollmentRefused, WorkerRevoked) as error:
        logger.error("%s", error)
        code = 1

    # An abandoned kernel thread may still run, and CPython would join it on a
    # normal exit. Its writes are fenced, so exit without waiting.
    logging.shutdown()
    os._exit(code)


if __name__ == "__main__":  # pragma: no cover
    main()
