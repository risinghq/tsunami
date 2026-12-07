"""The least-privilege queue roles, provisioned in a disposable test database."""

from urllib.parse import urlsplit

import asyncpg

from scripts.database import database_target

# A disposable role in a disposable database. The cluster trusts localhost.
ROLE_PASSWORD = "queue-role-test-password"


class Roles:
    """The three provisioned role names, and how to connect as one."""

    def __init__(self, database_url: str, suffix: str) -> None:
        self.database_url = database_url
        self.producer = f"tsdhn_test_producer_{suffix}"
        self.worker = f"tsdhn_test_worker_{suffix}"
        self.purger = f"tsdhn_test_purger_{suffix}"

    @property
    def all(self) -> tuple[str, ...]:
        return (self.producer, self.worker, self.purger)

    def url(self, role: str) -> str:
        name = urlsplit(self.database_url).path.lstrip("/")
        return database_target(
            self.database_url, name, user=role, password=ROLE_PASSWORD
        ).database_url

    async def connect(self, role: str) -> asyncpg.Connection:
        return await asyncpg.connect(self.url(role))
