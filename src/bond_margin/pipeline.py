"""Quality checks, then bond margin = asset yield minus benchmark yield at the same duration."""

import logging
from dataclasses import dataclass
from pathlib import Path

import pandas as pd
import yaml
from psycopg import Connection

from .curves.interpolate import benchmark_at
from .quality.missing import missing_values
from .quality.outliers import outliers

log = logging.getLogger(__name__)


@dataclass
class Report:
    results: pd.DataFrame  # id, spread, curve_source
    issues: pd.DataFrame  # id, column: missing values and outliers
    review: pd.DataFrame  # id, reason: rows a person should look at


@dataclass(frozen=True)
class Settings:
    buckets: tuple[float, ...]
    max_extrapolation_years: float
    outlier_threshold: float


def load_settings(path: str | Path) -> Settings:
    data = yaml.safe_load(Path(path).read_text())
    return Settings(
        tuple(float(b) for b in data["buckets"]),
        float(data["max_extrapolation_years"]),
        float(data["outlier_threshold"]),
    )


def run(frame: pd.DataFrame, curve: dict, settings: Settings) -> Report:
    unknown = sorted(set(curve) - set(settings.buckets))
    if unknown:
        raise ValueError(f"curve points {unknown} are not benchmark buckets")
    issues = pd.concat(
        [
            missing_values(frame, ["duration", "asset_yield"]).assign(check="missing"),
            outliers(frame, "asset_yield", settings.outlier_threshold).assign(check="outlier"),
        ],
        ignore_index=True,
    )
    bench = benchmark_at(frame["duration"], curve, settings.max_extrapolation_years)
    data = frame[["id"]].join(bench)
    data["spread"] = frame["asset_yield"] - data["benchmark_yield"]

    needs_review = data["curve_source"].isin(["extrapolated", "out_of_range"])
    review = data.loc[needs_review, ["id", "curve_source"]].rename(columns={"curve_source": "reason"})
    if len(review):
        log.warning("%d row(s) outside the benchmark curve need review", len(review))

    results = data.loc[data["spread"].notna(), ["id", "spread", "curve_source"]]
    return Report(results.reset_index(drop=True), issues, review.reset_index(drop=True))


def save(conn: Connection, report: Report) -> None:
    """Store computed spreads. The table is append-only, so a later run adds rows."""
    rows = [(int(i), float(s), str(c)) for i, s, c in report.results.itertuples(index=False)]
    copy_rows = "COPY results (txn_id, spread, curve_source) FROM STDIN"
    with conn.transaction(), conn.cursor() as cursor, cursor.copy(copy_rows) as copy:
        for row in rows:
            copy.write_row(row)
