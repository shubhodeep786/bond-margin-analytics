-- The same calculation as curves/interpolate.py and pipeline.py, run where the data is.
CREATE TABLE benchmark_curve (
    tenor double precision PRIMARY KEY CHECK (tenor > 0),
    yield double precision NOT NULL
);

CREATE PROCEDURE calculate_spreads(
    p_start date,
    p_end date,
    p_entity text,
    p_transaction_type text,
    p_asset_owner text,
    p_max_extrapolation double precision,
    INOUT p_saved bigint DEFAULT NULL
)
LANGUAGE plpgsql AS $$
BEGIN
    IF p_start IS NULL OR p_end IS NULL OR p_max_extrapolation IS NULL
       OR coalesce(btrim(p_entity), '') = ''
       OR coalesce(btrim(p_transaction_type), '') = ''
       OR coalesce(btrim(p_asset_owner), '') = '' THEN
        RAISE EXCEPTION 'every filter is required';
    END IF;
    IF p_start > p_end THEN
        RAISE EXCEPTION 'start date is after end date';
    END IF;
    IF (SELECT count(*) FROM benchmark_curve) < 2 THEN
        RAISE EXCEPTION 'a curve needs at least two known points';
    END IF;

    WITH pairs AS (
        SELECT tenor AS x0, yield AS y0,
               lead(tenor) OVER (ORDER BY tenor) AS x1,
               lead(yield) OVER (ORDER BY tenor) AS y1,
               row_number() OVER (ORDER BY tenor) AS n,
               count(*) OVER () AS total,
               min(tenor) OVER () AS shortest,
               max(tenor) OVER () AS longest
        FROM benchmark_curve
    ),
    segments AS (
        -- The first and last segments are open-ended, which gives extrapolation.
        SELECT x0, y0, x1, y1, shortest, longest,
               CASE WHEN n = 1 THEN '-infinity'::double precision ELSE x0 END AS low,
               CASE WHEN n = total - 1 THEN 'infinity'::double precision ELSE x1 END AS high
        FROM pairs WHERE x1 IS NOT NULL
    )
    INSERT INTO results (txn_id, spread, curve_source)
    SELECT t.id,
           t.asset_yield - CASE
               WHEN t.duration = s.x0 THEN s.y0
               WHEN t.duration = s.x1 THEN s.y1
               WHEN t.duration < s.x0 THEN s.y0 + (t.duration - s.x0) * (s.y1 - s.y0) / (s.x1 - s.x0)
               WHEN t.duration > s.x1 THEN s.y1 + (t.duration - s.x1) * (s.y1 - s.y0) / (s.x1 - s.x0)
               ELSE (s.y1 - s.y0) / (s.x1 - s.x0) * (t.duration - s.x0) + s.y0
           END,
           CASE
               WHEN t.duration IN (s.x0, s.x1) THEN 'observed'
               WHEN t.duration < s.x0 OR t.duration > s.x1 THEN 'extrapolated'
               ELSE 'interpolated'
           END
    FROM transactions t
    JOIN segments s ON t.duration >= s.low AND t.duration < s.high
    WHERE t.trade_date BETWEEN p_start AND p_end
      AND t.entity = p_entity
      AND t.transaction_type = p_transaction_type
      AND t.asset_owner = p_asset_owner
      AND t.asset_yield IS NOT NULL
      AND t.duration BETWEEN s.shortest - p_max_extrapolation AND s.longest + p_max_extrapolation;

    GET DIAGNOSTICS p_saved = ROW_COUNT;
END $$;
