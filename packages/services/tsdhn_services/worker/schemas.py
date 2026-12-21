"""The worker protocol's bodies, as the site sends them."""

from uuid import UUID

from pydantic import BaseModel

from tsdhn.domain import EarthquakeInput, Model
from tsdhn.engine import JobKind

__all__ = ["ClaimedJob", "UploadTarget", "UploadTargets"]


class ClaimedJob(BaseModel):
    """A leased job of one run. Every later call names `job_id` and `lease_token`."""

    job_id: UUID
    kind: JobKind
    lease_token: UUID
    attempt: int
    lease_seconds: float
    model: Model
    input: EarthquakeInput


class UploadTarget(BaseModel):
    """A presigned PUT for one output. The PUT must send `content_type`.

    When `content_encoding` is set, the worker compresses the file with it and
    sends it as the `Content-Encoding` header, so the store serves it that way.
    """

    name: str
    url: str
    content_type: str
    content_encoding: str | None = None
    expires_at: str


class UploadTargets(BaseModel):
    uploads: list[UploadTarget]
