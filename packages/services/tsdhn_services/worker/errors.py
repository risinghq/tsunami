import traceback
from dataclasses import dataclass

__all__ = ["Failure", "KernelFailed", "TransientInfraError"]

# A failure report keeps the end of the traceback, where the error is.
TRACEBACK_CHARS = 8000


class TransientInfraError(Exception):
    """An infrastructure error that is safe to retry."""


@dataclass(frozen=True)
class Failure:
    """What the site is told about a failed attempt.

    A plain value, so a failure in the kernel process crosses to the worker
    with its original type name and traceback.
    """

    error_type: str
    message: str
    traceback: str
    transient: bool

    @classmethod
    def of(cls, error: BaseException) -> Failure:
        return cls(
            error_type=type(error).__name__,
            message=str(error)[:2000],
            traceback="".join(traceback.format_exception(error))[-TRACEBACK_CHARS:],
            transient=isinstance(error, TransientInfraError),
        )


class KernelFailed(Exception):
    """The kernel process reported a failure or ended without a result."""

    def __init__(self, failure: Failure) -> None:
        super().__init__(f"{failure.error_type}: {failure.message}")
        self.failure = failure
