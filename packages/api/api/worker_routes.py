"""Routes for workers outside the main host, and the admin routes that manage them.

A remote worker never holds the compute API token. It enrolls with a one-time
code and then sends its own token, which `require_worker` checks.
"""

import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Header, HTTPException, status

from api.core import workers
from api.core.storage import iso
from api.schemas import (
    EnrollmentIssued,
    EnrollmentRequest,
    OpenEnrollment,
    RemoteWorker,
    RemoteWorkerList,
    WorkerCredential,
    WorkerEnrollRequest,
    WorkerIdentity,
)
from api.security import require_compute_api_token

admin_router = APIRouter(
    prefix="/api/v1/admin",
    dependencies=[Depends(require_compute_api_token)],
    tags=["admin"],
)
worker_router = APIRouter(prefix="/api/v1/worker", tags=["worker"])


async def require_worker(
    authorization: Annotated[str | None, Header()] = None,
) -> workers.RemoteWorker:
    """The enrolled, unrevoked worker that sent this request."""
    token = ""
    if authorization and authorization.startswith("Bearer "):
        token = authorization[len("Bearer ") :].strip()
    worker = await workers.authenticate(token) if token else None
    if worker is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid, missing or revoked worker token",
        )
    return worker


def _remote_worker(row: dict[str, Any]) -> RemoteWorker:
    return RemoteWorker(
        worker_id=str(row["id"]),
        name=row["name"],
        institution=row["institution"],
        created_at=row["created_at"].isoformat(),
        revoked_at=iso(row["revoked_at"]),
        last_seen_at=iso(row["last_seen_at"]),
        last_host=row["last_host"],
        last_image_digest=row["last_image_digest"],
    )


@admin_router.post(
    "/enrollments",
    response_model=EnrollmentIssued,
    status_code=status.HTTP_201_CREATED,
)
async def create_enrollment(req: EnrollmentRequest) -> EnrollmentIssued:
    """Issue a one-time code that lets one worker of `institution` join."""
    code, enrollment = await workers.create_enrollment(req.institution)
    return EnrollmentIssued(
        code=code,
        institution=enrollment["institution"],
        expires_at=enrollment["expires_at"].isoformat(),
    )


@admin_router.get("/remote-workers", response_model=RemoteWorkerList)
async def list_remote_workers() -> RemoteWorkerList:
    """Every enrolled worker, and the codes still waiting to be used."""
    rows = await workers.list_workers()
    open_codes = await workers.list_open_enrollments()
    return RemoteWorkerList(
        workers=[_remote_worker(row) for row in rows],
        open_enrollments=[
            OpenEnrollment(
                id=str(code["id"]),
                institution=code["institution"],
                created_at=code["created_at"].isoformat(),
                expires_at=code["expires_at"].isoformat(),
            )
            for code in open_codes
        ],
    )


@admin_router.post(
    "/remote-workers/{worker_id}/revoke",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def revoke_remote_worker(worker_id: uuid.UUID) -> None:
    """End a worker's token. Its next call is refused."""
    if await workers.revoke(worker_id) is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="No such worker"
        )


@worker_router.post(
    "/enroll",
    response_model=WorkerCredential,
    status_code=status.HTTP_201_CREATED,
)
async def enroll(req: WorkerEnrollRequest) -> WorkerCredential:
    """Trade a one-time enrollment code for this worker's own token."""
    enrolled = await workers.enroll(req.code, req.name)
    if enrolled is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="The enrollment code is unknown, used or expired",
        )
    token, worker = enrolled
    return WorkerCredential(
        worker_id=str(worker["id"]),
        name=worker["name"],
        institution=worker["institution"],
        token=token,
    )


@worker_router.get("/me", response_model=WorkerIdentity)
async def me(
    worker: Annotated[workers.RemoteWorker, Depends(require_worker)],
) -> WorkerIdentity:
    """Who the token belongs to. A worker calls this to check its token."""
    return WorkerIdentity(
        worker_id=str(worker["id"]),
        name=worker["name"],
        institution=worker["institution"],
    )
