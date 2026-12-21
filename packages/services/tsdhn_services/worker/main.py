"""The simulation worker's process: settings, signals and exit code.

The worker holds no database or storage credentials. It claims jobs from the
site's worker routes with its own token and PUTs outputs to presigned URLs.
"""

import asyncio
import contextlib
import logging
import os
import signal
import sys
from collections.abc import Mapping

import numba

from tsdhn_services.worker.credential import EnrollmentRefused
from tsdhn_services.worker.loop import serve
from tsdhn_services.worker.model_assets import require_model_assets
from tsdhn_services.worker.settings import ConfigurationError, WorkerSettings
from tsdhn_services.worker.site import WorkerRevoked, open_client

logger = logging.getLogger(__name__)


async def run(settings: WorkerSettings) -> None:
    """Run jobs through the site's worker routes until cancelled or due an update."""
    async with open_client(settings.api_url) as http:
        serving = asyncio.create_task(
            serve(
                http,
                credential_file=settings.credential_file,
                enrollment_code=settings.enrollment_code,
                name=settings.name,
                revision=settings.revision,
                kinds=settings.kinds,
                jobs_dir=settings.jobs_dir,
                concurrency=settings.concurrency,
                heartbeat_file=settings.heartbeat_file,
                exit_on_update=settings.exit_on_update,
            )
        )
        loop = asyncio.get_running_loop()
        for received in (signal.SIGTERM, signal.SIGINT):
            # `run_job` releases a running simulation, and the next worker resumes it.
            loop.add_signal_handler(received, serving.cancel)
        with contextlib.suppress(asyncio.CancelledError):
            await serving


def start(env: Mapping[str, str]) -> int:
    """Run the worker that `env` configures and return the process's exit code."""
    try:
        settings = WorkerSettings.from_env(env)
    except ConfigurationError as error:
        sys.stderr.writelines(f"error: {line}\n" for line in str(error).splitlines())
        return 1
    logging.basicConfig(
        level=settings.log_level,
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    )
    require_model_assets(floods="flood" in settings.kinds)
    if settings.numba_threads is not None:
        numba.set_num_threads(settings.numba_threads)
        logger.info(
            "numba parallel-region thread count capped to %d (TSDHN_NUMBA_THREADS)",
            settings.numba_threads,
        )
    try:
        asyncio.run(run(settings))
    except (EnrollmentRefused, WorkerRevoked) as error:
        logger.error("%s", error)
        return 1
    return 0


def main() -> None:
    code = start(os.environ)
    # An abandoned kernel thread may still run, and CPython would join it on a
    # normal exit. Its writes are fenced, so exit without waiting.
    logging.shutdown()
    os._exit(code)


if __name__ == "__main__":  # pragma: no cover
    main()
