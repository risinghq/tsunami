"""The worker's identity: a one-time enrollment code traded for a kept token."""

import asyncio
import json
import logging
import os
from dataclasses import asdict, dataclass
from pathlib import Path

import httpx2

from tsdhn_services.worker.site import send

__all__ = ["Credential", "EnrollmentRefused", "obtain_credential"]

logger = logging.getLogger(__name__)


class EnrollmentRefused(Exception):
    """The worker has no credential and cannot get one."""


@dataclass(frozen=True)
class Credential:
    worker_id: str
    name: str
    institution: str
    token: str


def _load(path: Path) -> Credential | None:
    try:
        stored = json.loads(path.read_text())
    except FileNotFoundError:
        return None
    return Credential(**stored)


def _save(path: Path, credential: Credential) -> None:
    """Write the credential readable by this user only, replacing it atomically."""
    path.parent.mkdir(parents=True, exist_ok=True)
    staged = path.with_name(path.name + ".new")
    fd = os.open(staged, os.O_CREAT | os.O_WRONLY | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as file:
        json.dump(asdict(credential), file)
    staged.replace(path)


async def obtain_credential(
    http: httpx2.AsyncClient, path: Path, *, code: str, name: str
) -> Credential:
    """Return the stored credential, enrolling with `code` when there is none."""
    stored = await asyncio.to_thread(_load, path)
    if stored is not None:
        return stored
    if not code:
        raise EnrollmentRefused(
            f"no credential at {path} and TSDHN_ENROLLMENT_CODE is empty. Ask an "
            "operator for an enrollment code."
        )
    response = await send(http, "POST", "enroll", json={"code": code, "name": name})
    if response.status_code == 403:
        raise EnrollmentRefused(
            "the site refused the enrollment code: it is unknown, used or expired. "
            "Ask an operator for a new one."
        )
    response.raise_for_status()
    credential = Credential(**response.json())
    await asyncio.to_thread(_save, path, credential)
    logger.info("enrolled as worker %s for %s", credential.name, credential.institution)
    return credential
