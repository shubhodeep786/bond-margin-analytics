# bond-margin-analytics

Checks fixed-income transactions, computes each one's bond margin over a benchmark curve, and lets
corrections be made only through a two-person approval. All data here is invented.

## How it works
1. Extraction requires date range, entity, transaction type and asset owner.
2. Missing values and outliers are reported by row id. Outliers are still calculated.
3. Benchmark yield is interpolated between known points. Outside them it is extrapolated and listed for
   review; past the configured limit no value is given.
4. Computed results are append-only. An admin proposes a correction; a different person with the
   approver role decides it, once.

## Run the tests
```bash
make setup lint test
```
The database tests are skipped unless `TEST_DATABASE_URL` points to a throwaway PostgreSQL:
```bash
docker run --rm -d --name spread-db -p 127.0.0.1:55432:5432 -e POSTGRES_HOST_AUTH_METHOD=trust postgres:16
TEST_DATABASE_URL=postgresql://postgres@127.0.0.1:55432/postgres make test
docker stop spread-db
```
`trust` allows connections without a password. Use it for this local test container only.

## Performance
`python scripts/bench.py` runs the checks and calculation on 100,000 rows. Median of five runs was
25 to 30 ms on an Intel Core Ultra 5 225H, in memory. It excludes database reads and writes.

### Calculation inside the database
`calculate_spreads` (`sql/migrations/V2__spread_procedure.sql`) does the same calculation as one `INSERT ... SELECT`,
so rows never leave PostgreSQL. `scripts/bench_database.py` compares it with the Python path, from reading the rows to
saving the results. Median of three runs on an Intel Core Ultra 5 225H, PostgreSQL 16 in Docker with default settings.
Runs are rolled back, so commit time is excluded.

| Transactions | Python: read, calculate, write | Procedure | Ratio |
| --- | --- | --- | --- |
| 100,000 | 0.99 s (0.21, 0.03, 0.75) | 1.00 s | 1.0x |
| 1,000,000 | 9.22 s (1.79, 0.21, 7.22) | 8.22 s | 1.1x |
| 3,000,000 | 35.00 s (5.29, 0.59, 29.12) | 23.52 s | 1.5x |

Both paths produced the same spread, to the last bit, for every saved row. Moving the calculation into the database
saves little below a few million rows, because writing the results dominates. In a separate run at 1,000,000 rows the
procedure took 7.6 to 7.9 s with the foreign key from `results` to `transactions` and 2.7 s without it. The key is
kept: it stops results that refer to no transaction.

## Limits
- User names are trusted; there is no sign-in.
- Configuration changes do not go through approval.
- Table owners can remove the triggers.
- The extraction query is read from the source tree, so use an editable install.

## Database migrations
Flyway (run through Docker) applies `sql/migrations/`. Set `DATABASE_URL`, then `make migrate`. Tests apply the
migrations themselves. Add a change as a new `V3__what_changed.sql`; never edit one that has been applied.
