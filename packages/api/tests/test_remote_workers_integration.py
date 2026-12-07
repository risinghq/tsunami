"""Remote worker enrollment and tokens, through the HTTP routes, against PostgreSQL."""

from __future__ import annotations

from collections.abc import AsyncIterator

import httpx2
import pytest
import pytest_asyncio
from rqueue import Queue

from api.core import db, workers
from api.main import app

pytestmark = pytest.mark.integration

TOKEN = "test-compute-api-token"
ADMIN = {"Authorization": f"Bearer {TOKEN}"}


@pytest_asyncio.fixture
async def client(
    queue: Queue, monkeypatch: pytest.MonkeyPatch
) -> AsyncIterator[httpx2.AsyncClient]:
    """The API on the test database. The `queue` fixture already opened the pool."""
    monkeypatch.setenv("COMPUTE_API_TOKEN", TOKEN)
    transport = httpx2.ASGITransport(app=app)
    async with httpx2.AsyncClient(transport=transport, base_url="http://api") as http:
        yield http


async def _issue_code(client: httpx2.AsyncClient, institution: str = "UNMSM") -> str:
    response = await client.post(
        "/api/v1/admin/enrollments", json={"institution": institution}, headers=ADMIN
    )
    assert response.status_code == 201
    return str(response.json()["code"])


async def _enroll(client: httpx2.AsyncClient, code: str) -> httpx2.Response:
    return await client.post(
        "/api/v1/worker/enroll", json={"code": code, "name": "gpu-01"}
    )


def _bearer(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


@pytest.mark.asyncio
async def test_a_code_enrolls_one_worker_whose_token_names_it(
    client: httpx2.AsyncClient,
) -> None:
    code = await _issue_code(client)

    enrolled = await _enroll(client, code)
    assert enrolled.status_code == 201
    credential = enrolled.json()
    assert credential["institution"] == "UNMSM"

    me = await client.get("/api/v1/worker/me", headers=_bearer(credential["token"]))
    assert me.status_code == 200
    assert me.json() == {
        "worker_id": credential["worker_id"],
        "name": "gpu-01",
        "institution": "UNMSM",
    }


@pytest.mark.asyncio
async def test_a_spent_code_is_refused(client: httpx2.AsyncClient) -> None:
    code = await _issue_code(client)
    assert (await _enroll(client, code)).status_code == 201

    again = await _enroll(client, code)

    assert again.status_code == 403
    listed = await client.get("/api/v1/admin/remote-workers", headers=ADMIN)
    assert len(listed.json()["workers"]) == 1


@pytest.mark.asyncio
async def test_an_expired_code_is_refused(client: httpx2.AsyncClient) -> None:
    code = await _issue_code(client)
    async with db.acquire() as conn:
        await conn.execute(
            "UPDATE compute.worker_enrollments SET expires_at = now() - interval '1 s'"
        )

    assert (await _enroll(client, code)).status_code == 403
    listed = await client.get("/api/v1/admin/remote-workers", headers=ADMIN)
    assert listed.json() == {"workers": [], "open_enrollments": []}


@pytest.mark.asyncio
async def test_an_unknown_code_is_refused(client: httpx2.AsyncClient) -> None:
    await _issue_code(client)

    assert (await _enroll(client, "tse_not-a-real-code")).status_code == 403


@pytest.mark.asyncio
async def test_the_admin_list_shows_open_codes_until_they_are_used(
    client: httpx2.AsyncClient,
) -> None:
    code = await _issue_code(client, "IGP")
    listed = (await client.get("/api/v1/admin/remote-workers", headers=ADMIN)).json()
    assert [entry["institution"] for entry in listed["open_enrollments"]] == ["IGP"]
    assert listed["workers"] == []

    await _enroll(client, code)

    listed = (await client.get("/api/v1/admin/remote-workers", headers=ADMIN)).json()
    assert listed["open_enrollments"] == []
    assert [worker["institution"] for worker in listed["workers"]] == ["IGP"]


@pytest.mark.asyncio
async def test_a_revoked_token_is_refused_and_revoking_again_keeps_the_first_time(
    client: httpx2.AsyncClient,
) -> None:
    credential = (await _enroll(client, await _issue_code(client))).json()
    revoke = f"/api/v1/admin/remote-workers/{credential['worker_id']}/revoke"

    assert (await client.post(revoke, headers=ADMIN)).status_code == 204
    first = (await client.get("/api/v1/admin/remote-workers", headers=ADMIN)).json()
    assert (await client.post(revoke, headers=ADMIN)).status_code == 204
    second = (await client.get("/api/v1/admin/remote-workers", headers=ADMIN)).json()

    me = await client.get("/api/v1/worker/me", headers=_bearer(credential["token"]))
    assert me.status_code == 401
    assert first["workers"][0]["revoked_at"] is not None
    assert second["workers"][0]["revoked_at"] == first["workers"][0]["revoked_at"]


@pytest.mark.asyncio
async def test_revoking_an_unknown_worker_is_not_found(
    client: httpx2.AsyncClient,
) -> None:
    response = await client.post(
        "/api/v1/admin/remote-workers/00000000-0000-0000-0000-000000000000/revoke",
        headers=ADMIN,
    )
    assert response.status_code == 404


@pytest.mark.asyncio
async def test_the_admin_routes_refuse_a_worker_token(
    client: httpx2.AsyncClient,
) -> None:
    credential = (await _enroll(client, await _issue_code(client))).json()

    response = await client.get(
        "/api/v1/admin/remote-workers", headers=_bearer(credential["token"])
    )

    assert response.status_code == 401


@pytest.mark.asyncio
async def test_the_compute_token_is_not_a_worker_token(
    client: httpx2.AsyncClient,
) -> None:
    assert (await client.get("/api/v1/worker/me", headers=ADMIN)).status_code == 401
    assert await workers.authenticate(TOKEN) is None
