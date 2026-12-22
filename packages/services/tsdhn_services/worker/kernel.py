"""One attempt's simulation, run in a process the worker can stop at once.

The kernel process and the worker talk over a pipe. The kernel sends each
progress step and waits for the worker's answer, so a step is recorded before
the simulation moves on. It ends by sending its result or its failure.
Stopping an attempt terminates the process, which stops the simulation even
inside a compiled loop, before the workspace claim is released.
"""

import asyncio
import contextlib
import ctypes
import multiprocessing
import os
import signal
import sys
from collections.abc import Awaitable, Callable, Coroutine
from multiprocessing.connection import Connection
from multiprocessing.process import BaseProcess
from pathlib import Path
from typing import Any

from tsdhn.domain import EarthquakeInput, JobKind, Model
from tsdhn.engine import SimulationResult, run_simulation
from tsdhn_services.worker.errors import Failure, KernelFailed
from tsdhn_services.worker.workspace import claim_workspace

__all__ = ["AbandonedAttempt", "ProgressWriter", "run_kernel"]

# A fresh interpreter: forking a process that runs an event loop and HTTP
# clients copies their state into the kernel.
_CONTEXT = multiprocessing.get_context("spawn")
# SIGTERM ends the kernel at once. SIGKILL follows if it has not.
STOP_SECONDS = 2.0
# A flood takes an hour or more and a forecast a few minutes, so a flood yields
# the CPU to any forecast on the same host.
FLOOD_NICENESS = 10
# linux/prctl.h
_PR_SET_PDEATHSIG = 1


class AbandonedAttempt(Exception):
    """Raised when the attempt no longer owns the job."""


ProgressWriter = Callable[[str, dict[str, Any]], Coroutine[Any, Any, bool]]
"""Records one progress step for the attempt, returning False once it lost the job."""


async def run_kernel[T](
    data: EarthquakeInput,
    work_dir: Path,
    *,
    attempt: int,
    model: Model,
    job: JobKind,
    write_progress: ProgressWriter,
    refusal: str,
    finish: Callable[[SimulationResult], Awaitable[T]],
) -> T:
    """Run one attempt's kernel under its workspace claim, then `finish` the result.

    `finish` runs while the claim is still held, because it reads the
    workspace. Cancelling the caller stops the kernel at once. Raises
    `AbandonedAttempt` with `refusal` as the message when `write_progress`
    reports the job lost, and `KernelFailed` when the simulation fails or its
    process dies.
    """
    claim, resume = claim_workspace(work_dir, attempt)
    try:
        conn, process = _start(data, work_dir, resume=resume, model=model, job=job)
        ended = False
        try:
            result = await _converse(conn, process, write_progress, refusal)
            ended = True
        except KernelFailed:
            ended = True
            raise
        finally:
            _stop(process, ended=ended)
            conn.close()
        return await finish(result)
    finally:
        claim.release()


def _start(
    data: EarthquakeInput, work_dir: Path, *, resume: bool, model: Model, job: JobKind
) -> tuple[Connection, BaseProcess]:
    conn, kernel_conn = _CONTEXT.Pipe()
    process = _CONTEXT.Process(
        target=_kernel,
        # The module's `run_simulation` is read here, so a test can replace it.
        args=(kernel_conn, run_simulation, os.getpid(), data, work_dir),
        kwargs={"resume": resume, "model": model, "job": job},
        name=f"kernel-{work_dir.name}",
        daemon=True,
    )
    try:
        process.start()
    except BaseException:
        conn.close()
        raise
    finally:
        kernel_conn.close()
    return conn, process


async def _converse(
    conn: Connection,
    process: BaseProcess,
    write_progress: ProgressWriter,
    refusal: str,
) -> SimulationResult:
    """Answer the kernel's progress steps until it sends its result."""
    while True:
        try:
            message = await _receive(conn)
        except EOFError:
            raise KernelFailed(await _ended(process)) from None
        match message:
            case ("progress", str() as step, dict() as details):
                if not await write_progress(step, details):
                    raise AbandonedAttempt(refusal)
                with contextlib.suppress(BrokenPipeError):
                    conn.send("recorded")
            case ("result", SimulationResult() as result):
                return result
            case ("failed", Failure() as failure):
                raise KernelFailed(failure)
            case _:
                raise RuntimeError(f"unexpected message from the kernel: {message!r}")


async def _receive(conn: Connection) -> Any:
    """Wait for the next message without blocking the event loop."""
    loop = asyncio.get_running_loop()
    while not conn.poll():
        readable: asyncio.Future[None] = loop.create_future()
        loop.add_reader(conn.fileno(), _wake, readable)
        try:
            await readable
        finally:
            loop.remove_reader(conn.fileno())
    return conn.recv()


def _wake(readable: asyncio.Future[None]) -> None:
    if not readable.done():
        readable.set_result(None)


async def _ended(process: BaseProcess) -> Failure:
    """The failure of a kernel that closed its pipe without a result."""
    await asyncio.to_thread(process.join, STOP_SECONDS)
    code = process.exitcode
    if code is None:
        how = "closed its pipe"
    elif code < 0:
        how = f"was killed by {signal.Signals(-code).name}"
    else:
        how = f"exited with code {code}"
    return Failure(
        error_type="KernelExited",
        message=f"the simulation process {how} before it sent a result",
        traceback="",
        transient=True,
    )


def _stop(process: BaseProcess, *, ended: bool) -> None:
    """End the kernel and wait for it, so nothing writes the workspace after.

    A kernel that `ended` with a result or a failure exits by itself, and is
    given the time to. A kernel still simulating is terminated at once.
    """
    if ended:
        process.join(STOP_SECONDS)
    if process.is_alive():
        process.terminate()
        process.join(STOP_SECONDS)
    if process.is_alive():
        process.kill()
        process.join()
    process.close()


def _kernel(
    conn: Connection,
    simulate: Callable[..., SimulationResult],
    worker: int,
    data: EarthquakeInput,
    work_dir: Path,
    **options: Any,
) -> None:
    """The kernel process: run the simulation and send what it ends with."""
    _die_with(worker)
    # The worker owns shutdown. A Ctrl-C reaches the whole process group.
    signal.signal(signal.SIGINT, signal.SIG_IGN)
    if options.get("job") == "flood":
        os.nice(FLOOD_NICENESS)

    def progress(step: str, details: dict[str, Any]) -> None:
        conn.send(("progress", step, details))
        conn.recv()

    try:
        result = simulate(data, work_dir, on_progress=progress, **options)
        conn.send(("result", result))
    except Exception as e:  # noqa: BLE001 - the worker reports every failure
        conn.send(("failed", Failure.of(e)))


def _die_with(worker: int) -> None:
    """Have the kernel killed when the worker dies.

    The worker holds the workspace lock, so a kernel that outlived it could
    write a workspace another attempt has claimed.
    """
    if sys.platform == "linux":
        ctypes.CDLL(None).prctl(_PR_SET_PDEATHSIG, signal.SIGKILL)
    if os.getppid() != worker:
        os._exit(1)
