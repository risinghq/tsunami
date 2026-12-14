"""Create the compute schema.

Run this before applying the queue schema. The command connects as the database
owner.
"""

import logging
from pathlib import Path

import psycopg

from api.core.settings import COMPUTE_DATABASE_URL

logger = logging.getLogger(__name__)

MIGRATIONS_DIR = Path(__file__).parent / "migrations"

# Serializes concurrent `tsdhn-compute-migrate` runs, such as two Compose stacks.
_MIGRATION_LOCK_ID = 0x7364686E


def install_compute_schema(
    conn: psycopg.Connection[tuple[str, ...]], migrations_dir: Path = MIGRATIONS_DIR
) -> list[str]:
    """Apply the numbered `*.sql` files that are not recorded yet, in name order.

    Returns the versions applied by this call. Each file runs in the caller's
    transaction, so a failure leaves the schema as it was.
    """
    conn.execute("SELECT pg_advisory_xact_lock(%s)", [_MIGRATION_LOCK_ID])
    conn.execute("CREATE SCHEMA IF NOT EXISTS compute")
    conn.execute(
        "CREATE TABLE IF NOT EXISTS compute.schema_migrations ("
        "version text PRIMARY KEY, applied_at timestamptz NOT NULL DEFAULT now())"
    )
    applied = {
        row[0] for row in conn.execute("SELECT version FROM compute.schema_migrations")
    }
    newly_applied = []
    for path in sorted(migrations_dir.glob("*.sql")):
        if path.stem in applied:
            continue
        conn.execute(path.read_text())
        conn.execute(
            "INSERT INTO compute.schema_migrations (version) VALUES (%s)", [path.stem]
        )
        newly_applied.append(path.stem)
    return newly_applied


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s - %(message)s")
    with psycopg.connect(COMPUTE_DATABASE_URL, connect_timeout=5) as conn:
        applied = install_compute_schema(conn)
        conn.commit()
    logger.info("compute migrations applied: %s", ", ".join(applied) or "none pending")


if __name__ == "__main__":  # pragma: no cover
    main()
