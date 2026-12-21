"""Python versus stored procedure, from database to saved results.

`BENCH_DATABASE_URL=postgresql://... python scripts/bench_database.py [rows ...]` against a throwaway database.
"""

import math
import os
import statistics
import sys
import time
from datetime import date
from pathlib import Path

import psycopg

from bond_margin import in_database, pipeline, synthetic
from bond_margin.extract.filters import Filters, extract
from bond_margin.migrate import migrate

URL = os.environ["BENCH_DATABASE_URL"]
FILTERS = Filters(date(2026, 1, 1), date(2026, 3, 31), "ENTITY_A", "purchase", "OWNER_A")
SETTINGS = pipeline.load_settings(Path(__file__).parents[1] / "config" / "buckets.yml")
COMPARE = """
SELECT count(*), count(*) FILTER (WHERE p.spread = s.spread), max(abs(p.spread - s.spread)),
       count(*) FILTER (WHERE p.curve_source <> s.curve_source OR p.txn_id IS NULL OR s.txn_id IS NULL)
FROM (SELECT * FROM results WHERE id <= %(last)s) p
FULL JOIN (SELECT * FROM results WHERE id > %(last)s) s USING (txn_id)
"""


def load(conn, rows: int) -> None:
    frame, _ = synthetic.transactions(rows, defects=rows // 1000)
    with conn.cursor() as cursor, cursor.copy("COPY transactions FROM STDIN") as copy:
        for row in frame.itertuples(index=False):
            copy.write_row([None if isinstance(v, float) and math.isnan(v) else v for v in row])
    in_database.set_curve(conn, synthetic.CURVE)
    conn.execute("ANALYZE transactions")


def timed(step):
    start = time.perf_counter()
    value = step()
    return value, time.perf_counter() - start


def python_run(conn) -> list[float]:
    frame, read = timed(lambda: extract(conn, FILTERS))
    report, calculate = timed(lambda: pipeline.run(frame, synthetic.CURVE, SETTINGS))
    _, write = timed(lambda: pipeline.save(conn, report))
    return [read, calculate, write]


def sql_run(conn) -> float:
    return timed(lambda: in_database.calculate(conn, FILTERS, SETTINGS.max_extrapolation_years))[1]


for rows in [int(a) for a in sys.argv[1:]] or [100_000, 1_000_000, 3_000_000]:
    schema = f"bench_{rows}"
    migrate(URL, schema=schema)
    with psycopg.connect(URL, autocommit=True) as conn:
        conn.execute(f"SET search_path TO {schema}")
        load(conn, rows)
        python, sql = [], []
        for _ in range(3):  # each run is rolled back, so all start from an empty results table
            for run, times in ((python_run, python), (sql_run, sql)):
                with conn.transaction(force_rollback=True):
                    times.append(run(conn))
        with conn.transaction(force_rollback=True):
            python_run(conn)
            last = conn.execute("SELECT max(id) FROM results").fetchone()[0]
            sql_run(conn)
            total, exact, worst, wrong = conn.execute(COMPARE, {"last": last}).fetchone()
        read, calculate, write = (statistics.median(stage) for stage in zip(*python, strict=True))
        whole = statistics.median(sum(t) for t in python)
        fast = statistics.median(sql)
        print(f"rows={rows} python={whole:.2f}s (read {read:.2f}, checks+calc {calculate:.2f}, write {write:.2f}) "
              f"procedure={fast:.2f}s ratio={whole / fast:.1f}x results={total} exact={exact} "
              f"max_diff={worst} mismatched={wrong}", flush=True)
        conn.execute(f"DROP SCHEMA {schema} CASCADE")
