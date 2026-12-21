"""The site's worker routes, as a worker calls them."""

import asyncio
import gzip
import traceback
from typing import Any

import httpx2

from tsdhn.domain import JobKind
from tsdhn.engine import SimulationResult
from tsdhn_services.worker.errors import TransientInfraError
from tsdhn_services.worker.schemas import ClaimedJob, UploadTargets

__all__ = [
    "PROTOCOL",
    "LeaseGone",
    "ReleaseRefused",
    "Site",
    "WorkerRevoked",
    "open_client",
    "send",
]

# The site holds a claim open for up to 20 seconds, so a read waits longer.
HTTP_TIMEOUT = httpx2.Timeout(30.0, read=60.0)
# A failure report keeps the end of the traceback, where the error is.
TRACEBACK_CHARS = 8000
# The protocol this image speaks. The site refuses a claim below its MIN_PROTOCOL
# (apps/web/src/lib/schema/job.ts) with 426.
PROTOCOL = 3
# The commit of the newest registered release, sent with every answer to a claim.
RELEASE_HEADER = "x-tsdhn-release"

# The progress fields the site accepts. The kernel also reports the list of
# outputs at the end, which `complete` carries instead.
_PROGRESS_FIELDS = (
    "step",
    "step_index",
    "total_steps",
    "fraction",
    "calculation",
    "travel_times",
)


class WorkerRevoked(Exception):
    """The site refused this worker's token: it was revoked or never existed."""


class LeaseGone(Exception):
    """The site answered 409: this worker no longer holds the job."""


class ReleaseRefused(Exception):
    """The site answered 426: this image is too old or not a registered release."""


def open_client(base_url: str) -> httpx2.AsyncClient:
    return httpx2.AsyncClient(base_url=base_url, timeout=HTTP_TIMEOUT)


async def send(
    http: httpx2.AsyncClient, method: str, url: str, **kwargs: Any
) -> httpx2.Response:
    """Send one request, turning an unreachable or failing server into a retryable error."""
    try:
        response = await http.request(method, url, **kwargs)
    except httpx2.TransportError as e:
        raise TransientInfraError(f"{method} {url} did not get an answer: {e}") from e
    if response.status_code >= 500:
        raise TransientInfraError(f"{method} {url} answered {response.status_code}")
    return response


class Site:
    """The worker routes, called with this worker's token."""

    def __init__(
        self,
        http: httpx2.AsyncClient,
        token: str,
        revision: str | None = None,
        kinds: tuple[JobKind, ...] = ("wave",),
    ) -> None:
        self._http = http
        self._auth = {"Authorization": f"Bearer {token}"}
        self._revision = revision
        self._kinds = kinds
        self._release: str | None = None

    @property
    def has_newer_release(self) -> bool:
        """Whether the last claim named a release other than this image."""
        return self._release is not None and self._release != self._revision

    async def _post(self, path: str, body: dict[str, Any]) -> httpx2.Response:
        response = await send(self._http, "POST", path, json=body, headers=self._auth)
        if response.status_code == 401:
            raise WorkerRevoked(
                "the site refused this worker's token. Delete the credential file "
                "and enroll again with a new code."
            )
        if response.status_code == 409:
            raise LeaseGone(response.json().get("detail", "lease lost"))
        if response.status_code == 426:
            raise ReleaseRefused(response.json().get("detail", "update this worker"))
        response.raise_for_status()
        return response

    async def _job_post(
        self, job: ClaimedJob, action: str, **body: Any
    ) -> httpx2.Response:
        return await self._post(
            f"jobs/{job.job_id}/{action}",
            {"lease_token": str(job.lease_token), **body},
        )

    async def claim(self, host: str) -> ClaimedJob | None:
        response = await self._post(
            "jobs/claim",
            {
                "host": host,
                "protocol": PROTOCOL,
                "revision": self._revision,
                "kinds": list(self._kinds),
            },
        )
        self._release = response.headers.get(RELEASE_HEADER)
        if response.status_code == 204:
            return None
        return ClaimedJob.model_validate(response.json())

    async def heartbeat(self, job: ClaimedJob) -> None:
        await self._job_post(job, "heartbeat")

    async def progress(
        self, job: ClaimedJob, message: str, details: dict[str, Any]
    ) -> None:
        fields = {key: details[key] for key in _PROGRESS_FIELDS if key in details}
        await self._job_post(job, "progress", message=message, **fields)

    async def upload(self, job: ClaimedJob, result: SimulationResult) -> list[str]:
        """PUT each `object` output to its presigned URL; return every output name."""
        files = {output.name: output for output in result.outputs.objects()}
        response = await self._job_post(job, "uploads", outputs=list(files))
        for target in UploadTargets.model_validate(response.json()).uploads:
            content = await asyncio.to_thread(files[target.name].path.read_bytes)
            headers = {"Content-Type": target.content_type}
            if target.content_encoding == "gzip":
                content = await asyncio.to_thread(gzip.compress, content, 6)
                headers["Content-Encoding"] = "gzip"
            stored = await send(
                self._http, "PUT", target.url, content=content, headers=headers
            )
            if stored.status_code >= 300:
                raise TransientInfraError(
                    f"the object store refused {target.name} with {stored.status_code}"
                )
        return list(result.outputs.by_name())

    async def complete(
        self, job: ClaimedJob, result: SimulationResult, outputs: list[str]
    ) -> None:
        # Only a wave job computes arrival times, and the run keeps its source from it.
        wave = (
            {
                "calculation": result.calculation.model_dump(mode="json"),
                "travel_times": result.travel_times.model_dump(mode="json"),
            }
            if result.travel_times is not None
            else {}
        )
        await self._job_post(
            job,
            "complete",
            **wave,
            outputs=outputs,
            documents=await asyncio.to_thread(result.outputs.documents),
        )

    async def release(self, job: ClaimedJob) -> None:
        await self._job_post(job, "release")

    async def fail(self, job: ClaimedJob, error: Exception, *, transient: bool) -> None:
        await self._job_post(
            job,
            "fail",
            error_type=type(error).__name__,
            message=str(error)[:2000],
            traceback="".join(traceback.format_exception(error))[-TRACEBACK_CHARS:],
            transient=transient,
        )
