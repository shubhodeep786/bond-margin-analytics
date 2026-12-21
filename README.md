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

## Limits
- User names are trusted; there is no sign-in.
- Configuration changes do not go through approval.
- Table owners can remove the triggers.
- The extraction query is read from the source tree, so use an editable install.

## Database migrations
Flyway (run through Docker) applies `sql/migrations/`. Set `DATABASE_URL`, then `make migrate`. Tests apply the
migrations themselves. Add a change as a new `V2__what_changed.sql`; never edit one that has been applied.
