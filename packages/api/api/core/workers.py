"""Remote workers: enrollment codes, worker tokens and revocation.

An admin issues a one-time code for an institution. A worker trades the code
once for its own token and sends that token on every later call. Codes and
tokens carry 256 random bits, so a plain SHA-256 digest is enough to store
them: there is nothing to brute-force that a salt or a slow hash would protect.
"""

import hashlib
import secrets
import uuid
from datetime import datetime, timedelta
from typing import Any

from api.core.db import acquire, transient_connection_errors

__all__ = [
    "ENROLLMENT_LIFETIME",
    "Enrollment",
    "RemoteWorker",
    "authenticate",
    "create_enrollment",
    "enroll",
    "list_open_enrollments",
    "list_workers",
    "record_seen",
    "revoke",
]

ENROLLMENT_LIFETIME = timedelta(days=7)

# The prefixes let a secret scanner and a person tell the two secrets apart.
_CODE_PREFIX = "tse_"
_TOKEN_PREFIX = "tsw_"  # noqa: S105 - a prefix, not a secret

_WORKER_COLUMNS = """
  id, name, institution, created_at, revoked_at, last_seen_at, last_host,
  last_image_digest
"""


def _digest(secret: str) -> bytes:
    return hashlib.sha256(secret.encode()).digest()


def _new_secret(prefix: str) -> str:
    return prefix + secrets.token_urlsafe(32)


Enrollment = dict[str, Any]
RemoteWorker = dict[str, Any]


async def create_enrollment(institution: str) -> tuple[str, Enrollment]:
    """Store a new code for `institution`. The code is returned only here."""
    code = _new_secret(_CODE_PREFIX)
    async with acquire() as conn, transient_connection_errors(conn):
        row = await conn.fetchrow(
            """
            INSERT INTO compute.worker_enrollments
              (id, institution, code_hash, expires_at)
            VALUES ($1, $2, $3, now() + $4::interval)
            RETURNING id, institution, created_at, expires_at
            """,
            uuid.uuid4(),
            institution,
            _digest(code),
            ENROLLMENT_LIFETIME,
        )
    if row is None:
        raise RuntimeError("The enrollment code was not stored")
    return code, dict(row)


async def list_open_enrollments() -> list[Enrollment]:
    """Codes not used yet and not expired, newest first."""
    async with acquire() as conn, transient_connection_errors(conn):
        rows = await conn.fetch(
            """
            SELECT id, institution, created_at, expires_at
            FROM compute.worker_enrollments
            WHERE used_at IS NULL AND expires_at > now()
            ORDER BY created_at DESC
            """
        )
    return [dict(row) for row in rows]


async def enroll(code: str, name: str) -> tuple[str, RemoteWorker] | None:
    """Trade an open code for a new worker and its token.

    Returns None for a code that is unknown, used or expired; the caller does
    not learn which. The code is spent and the worker created in one
    statement, so two workers racing on one code get one worker between them.
    """
    token = _new_secret(_TOKEN_PREFIX)
    async with acquire() as conn, transient_connection_errors(conn):
        row = await conn.fetchrow(
            f"""
            WITH spent AS (
              UPDATE compute.worker_enrollments
              SET used_at = now()
              WHERE code_hash = $1 AND used_at IS NULL AND expires_at > now()
              RETURNING id, institution
            )
            INSERT INTO compute.workers
              (id, enrollment_id, name, institution, token_hash)
            SELECT $2, spent.id, $3, spent.institution, $4 FROM spent
            RETURNING {_WORKER_COLUMNS}
            """,  # noqa: S608 - the column list is a constant
            _digest(code),
            uuid.uuid4(),
            name,
            _digest(token),
        )
    if row is None:
        return None
    return token, dict(row)


async def authenticate(token: str) -> RemoteWorker | None:
    """The worker that owns `token`, or None if it is unknown or revoked."""
    if not token.startswith(_TOKEN_PREFIX):
        return None
    async with acquire() as conn, transient_connection_errors(conn):
        row = await conn.fetchrow(
            f"SELECT {_WORKER_COLUMNS} FROM compute.workers "  # noqa: S608
            "WHERE token_hash = $1 AND revoked_at IS NULL",
            _digest(token),
        )
    return dict(row) if row is not None else None


async def list_workers() -> list[RemoteWorker]:
    """Every enrolled worker, revoked ones included, newest first."""
    async with acquire() as conn, transient_connection_errors(conn):
        rows = await conn.fetch(
            f"SELECT {_WORKER_COLUMNS} FROM compute.workers "  # noqa: S608
            "ORDER BY created_at DESC"
        )
    return [dict(row) for row in rows]


async def revoke(worker_id: uuid.UUID) -> datetime | None:
    """Revoke a worker's token. Returns when it was revoked, None if unknown.

    Revoking twice keeps the first time.
    """
    async with acquire() as conn, transient_connection_errors(conn):
        revoked_at: datetime | None = await conn.fetchval(
            """
            UPDATE compute.workers
            SET revoked_at = coalesce(revoked_at, now())
            WHERE id = $1
            RETURNING revoked_at
            """,
            worker_id,
        )
    return revoked_at


async def record_seen(
    worker_id: uuid.UUID, *, host: str | None, image_digest: str | None
) -> None:
    """Stamp when a worker last asked for work, from which host and image."""
    async with acquire() as conn, transient_connection_errors(conn):
        await conn.execute(
            """
            UPDATE compute.workers
            SET last_seen_at = now(),
                last_host = coalesce($2, last_host),
                last_image_digest = coalesce($3, last_image_digest)
            WHERE id = $1
            """,
            worker_id,
            host,
            image_digest,
        )
