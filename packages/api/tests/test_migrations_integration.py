"""The compute schema migrations against a real PostgreSQL."""

import uuid
from pathlib import Path

import psycopg
import pytest
from psycopg.types.json import Jsonb

from api import migrate

pytestmark = pytest.mark.integration


def test_install_compute_schema_records_versions_and_applies_each_once(
    isolated_database: str, tmp_path: Path
) -> None:
    (tmp_path / "0001_first.sql").write_text("CREATE TABLE compute.probe (a integer);")
    (tmp_path / "0002_second.sql").write_text(
        "ALTER TABLE compute.probe ADD b integer;"
    )

    with psycopg.connect(isolated_database) as conn:
        first = migrate.install_compute_schema(conn, tmp_path)
        again = migrate.install_compute_schema(conn, tmp_path)
        (tmp_path / "0003_third.sql").write_text(
            "ALTER TABLE compute.probe RENAME COLUMN b TO c;"
        )
        third = migrate.install_compute_schema(conn, tmp_path)
        columns = [
            row[0]
            for row in conn.execute(
                "SELECT column_name FROM information_schema.columns "
                "WHERE table_schema = 'compute' AND table_name = 'probe' "
                "ORDER BY ordinal_position"
            )
        ]

    assert first == ["0001_first", "0002_second"]
    assert again == []
    assert third == ["0003_third"]
    assert columns == ["a", "c"]


def _legacy_job(
    conn: psycopg.Connection[tuple[str, ...]],
    created_at: str,
    dia: str,
    hhmm: str,
    arrivals: dict[str, str],
) -> uuid.UUID:
    job_id = uuid.uuid4()
    conn.execute(
        "INSERT INTO compute.jobs "
        "(id, simulation_id, status, model, input_params, travel_times, created_at) "
        "VALUES (%s, %s, 'completed', 'legacy', %s, %s, %s)",
        [
            job_id,
            uuid.uuid4(),
            Jsonb(
                {
                    "Mw": 8.0,
                    "h": 10.0,
                    "lat0": -12.0,
                    "lon0": -77.0,
                    "dia": dia,
                    "hhmm": hhmm,
                }
            ),
            Jsonb(
                {
                    "arrival_times": arrivals,
                    "distances": {"Callao": 50.0},
                    "epicenter_info": {"date": dia},
                }
            ),
            created_at,
        ],
    )
    return job_id


def test_event_origin_migration_resolves_day_and_clock_to_instants(
    isolated_database: str,
) -> None:
    with psycopg.connect(isolated_database) as conn:
        conn.execute(
            "DELETE FROM compute.schema_migrations WHERE version = '0004_event_origin'"
        )
        last_month = _legacy_job(
            conn,
            "2026-03-10T12:00:00Z",
            "23",
            "2215",
            {"Callao": "23:40 23Feb", "Ilo": "00:30 24Feb"},
        )
        skips_short_month = _legacy_job(
            conn, "2026-03-10T12:00:00Z", "31", "0805", {"Callao": "08:30 31Jan"}
        )
        unreadable = _legacy_job(conn, "2026-03-10T12:00:00Z", "12", "9999", {})
        applied = migrate.install_compute_schema(conn)
        rows = {
            row[0]: (row[1], row[2])
            for row in conn.execute(
                "SELECT id, input_params, travel_times FROM compute.jobs"
            )
        }

    assert applied == ["0004_event_origin"]
    assert rows[last_month] == (
        {
            "Mw": 8.0,
            "h": 10.0,
            "lat0": -12.0,
            "lon0": -77.0,
            "origin": "2026-02-23T22:15:00Z",
        },
        {
            "arrival_times": {
                "Callao": "2026-02-23T23:40:00Z",
                "Ilo": "2026-02-24T00:30:00Z",
            },
            "distances": {"Callao": 50.0},
        },
    )
    assert rows[skips_short_month][0]["origin"] == "2026-01-31T08:05:00Z"
    assert rows[skips_short_month][1]["arrival_times"] == {
        "Callao": "2026-01-31T08:30:00Z"
    }
    assert rows[unreadable][0]["origin"] == "2026-03-10T12:00:00Z"
    assert rows[unreadable][1]["arrival_times"] == {}


def test_install_compute_schema_rolls_back_a_failing_migration(
    isolated_database: str, tmp_path: Path
) -> None:
    (tmp_path / "0001_broken.sql").write_text(
        "CREATE TABLE compute.probe (a integer); SELECT 1/0;"
    )

    with psycopg.connect(isolated_database) as conn:
        with pytest.raises(psycopg.errors.DivisionByZero):
            migrate.install_compute_schema(conn, tmp_path)
        conn.rollback()
        probe = conn.execute("SELECT to_regclass('compute.probe')").fetchone()

    assert probe == (None,)


def test_the_migrate_command_installs_the_schema(
    isolated_database: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(migrate, "COMPUTE_DATABASE_URL", isolated_database)
    with psycopg.connect(isolated_database) as conn:
        conn.execute("DROP SCHEMA compute CASCADE")
        conn.commit()

    migrate.main()

    with psycopg.connect(isolated_database) as conn:
        jobs_table = conn.execute("SELECT to_regclass('compute.jobs')").fetchone()

    assert jobs_table == ("compute.jobs",)
