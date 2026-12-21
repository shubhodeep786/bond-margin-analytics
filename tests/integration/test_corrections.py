"""Against a real, throwaway PostgreSQL database named by TEST_DATABASE_URL."""

import os
from datetime import date
from pathlib import Path

import psycopg
import pytest

from bond_margin import in_database, pipeline, synthetic
from bond_margin.approval.maker_checker import NotAllowed
from bond_margin.extract.filters import Filters, extract
from bond_margin.migrate import migrate
from bond_margin.overrides import versions

ROOT = Path(__file__).parents[2]
URL = os.environ.get("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not URL, reason="TEST_DATABASE_URL is not set")


@pytest.fixture
def conn():
    with psycopg.connect(URL, autocommit=True) as connection:
        connection.execute("DROP SCHEMA IF EXISTS spread_test CASCADE")
        connection.execute("SET search_path TO spread_test")
        migrate(URL, schema="spread_test")
        connection.execute("INSERT INTO users VALUES ('asha', 'admin'), ('bo', 'approver')")
        connection.execute(
            """INSERT INTO transactions VALUES
               (1, '2026-01-10', 'E', 'purchase', 'O', 2, 6), (2, '2026-01-10', 'OTHER', 'purchase', 'O', 2, 6)"""
        )
        connection.execute("INSERT INTO results (txn_id, spread, curve_source) VALUES (1, 1.9, 'observed')")
        yield connection
        connection.execute("DROP SCHEMA spread_test CASCADE")


def test_extract_applies_every_filter(conn):
    frame = extract(conn, Filters(date(2026, 1, 1), date(2026, 1, 31), "E", "purchase", "O"))
    assert list(frame["id"]) == [1]


def test_only_approved_corrections_count_and_the_original_stays(conn):
    first = versions.propose(conn, 1, 2.5, "stale price", "asha")
    assert versions.current_spread(conn, 1) == 1.9
    versions.decide(conn, 1, first, True, "bo")
    second = versions.propose(conn, 1, 9.0, "typo", "asha")
    versions.decide(conn, 1, second, False, "bo")
    assert (first, second) == (1, 2)
    assert versions.current_spread(conn, 1) == 2.5
    assert conn.execute("SELECT spread FROM results WHERE id = 1").fetchone()[0] == 1.9


def test_roles_and_self_approval(conn):
    with pytest.raises(NotAllowed):
        versions.propose(conn, 1, 2.0, "x", "bo")
    version = versions.propose(conn, 1, 2.0, "x", "asha")
    with pytest.raises(NotAllowed):
        versions.decide(conn, 1, version, True, "asha")
    conn.execute("UPDATE users SET role = 'approver' WHERE name = 'asha'")
    with pytest.raises(NotAllowed, match="cannot decide"):
        versions.decide(conn, 1, version, True, "asha")


@pytest.mark.parametrize(
    "statement",
    [
        "UPDATE results SET spread = 0",
        "DELETE FROM corrections",
        "UPDATE corrections SET spread = 0, status = 'approved', decided_by = 'bo'",
        "UPDATE corrections SET status = 'approved', decided_by = 'asha'",
    ],
)
def test_database_refuses_rewrites(conn, statement):
    versions.propose(conn, 1, 2.0, "x", "asha")
    with pytest.raises((psycopg.errors.RaiseException, psycopg.errors.CheckViolation)):
        conn.execute(statement)


def test_extract_compute_and_save(conn):
    frame = extract(conn, Filters(date(2026, 1, 1), date(2026, 1, 31), "E", "purchase", "O"))
    report = pipeline.run(frame, synthetic.CURVE, pipeline.load_settings(ROOT / "config" / "buckets.yml"))
    pipeline.save(conn, report)
    rows = conn.execute("SELECT txn_id, spread FROM results WHERE id > 1").fetchall()
    assert rows == [(1, pytest.approx(1.9))]


def test_the_procedure_matches_the_python_calculation(conn):
    curve = {1: 4.0, 3: 5.0, 5: 5.5}
    durations = [None, -2, -1.5, 0, 0.5, 1, 1.7, 2, 3, 4.33, 5, 7, 10, 10.01, 40]  # nodes, limits, gaps
    for number, duration in enumerate(durations, 100):
        conn.execute(
            "INSERT INTO transactions VALUES (%s, '2026-02-01', 'P', 'purchase', 'O', %s, 6.125)", (number, duration)
        )
    conn.execute("INSERT INTO transactions VALUES (200, '2026-02-01', 'P', 'purchase', 'O', 2, NULL)")
    filters = Filters(date(2026, 2, 1), date(2026, 2, 1), "P", "purchase", "O")
    settings = pipeline.Settings(tuple(curve), max_extrapolation_years=5, outlier_threshold=6)
    expected = pipeline.run(extract(conn, filters), curve, settings).results
    in_database.set_curve(conn, curve)

    saved = in_database.calculate(conn, filters, 5)

    rows = conn.execute("SELECT txn_id, spread, curve_source FROM results WHERE txn_id >= 100 ORDER BY 1").fetchall()
    assert saved == len(expected) == len(rows)
    for row, want in zip(rows, expected.itertuples(index=False), strict=True):
        assert (row[0], row[2]) == (want.id, want.curve_source)
        assert row[1] == pytest.approx(want.spread, abs=1e-12)


@pytest.mark.parametrize("entity", ["", None])
def test_the_procedure_requires_every_filter(conn, entity):
    with pytest.raises(psycopg.errors.RaiseException, match="filter is required"):
        conn.execute("CALL calculate_spreads('2026-01-01', '2026-01-31', %s, 'purchase', 'O', 5)", (entity,))
