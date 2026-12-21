"""Run the calculation inside PostgreSQL. Quality checks stay in pipeline.py."""

from dataclasses import astuple

from psycopg import Connection

from .extract.filters import Filters


def set_curve(conn: Connection, curve: dict[float, float]) -> None:
    with conn.transaction(), conn.cursor() as cursor:
        cursor.execute("DELETE FROM benchmark_curve")
        cursor.executemany("INSERT INTO benchmark_curve VALUES (%s, %s)", list(curve.items()))


def calculate(conn: Connection, filters: Filters, max_extrapolation: float) -> int:
    """Store spreads for the selected transactions and return how many."""
    return conn.execute(
        "CALL calculate_spreads(%s, %s, %s, %s, %s, %s)", (*astuple(filters), max_extrapolation)
    ).fetchone()[0]
