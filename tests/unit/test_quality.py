from datetime import date
from pathlib import Path

import pandas as pd
import pytest

from bond_margin import pipeline, synthetic
from bond_margin.extract.filters import Filters
from bond_margin.quality.missing import missing_values
from bond_margin.quality.outliers import outliers

SETTINGS = pipeline.load_settings(Path(__file__).parents[2] / "config" / "buckets.yml")


def test_every_seeded_defect_is_reported():
    frame, seeded = synthetic.transactions(5000, defects=20)
    report = pipeline.run(frame, synthetic.CURVE, SETTINGS)
    missing = report.issues[report.issues["check"] == "missing"]
    for column in ("duration", "asset_yield"):
        assert set(missing[missing["column"] == column]["id"]) == seeded[column]
    assert set(report.issues[report.issues["check"] == "outlier"]["id"]) == seeded["outlier"]
    assert len(report.results) == 5000 - 40  # rows with a missing input have no spread


def test_checks_accept_clean_and_empty_input():
    clean = pd.DataFrame({"id": [1, 2, 3], "v": [1.0, 1.1, 0.9]})
    for frame in (clean, clean.iloc[0:0]):
        assert missing_values(frame, ["v"]).empty
        assert outliers(frame, "v", 6.0).empty


def test_outlier_among_identical_values():
    frame = pd.DataFrame({"id": [1, 2, 3, 4], "v": [5.0, 5.0, 5.0, 50.0]})
    assert list(outliers(frame, "v", 6.0)["id"]) == [4]


@pytest.mark.parametrize("change", [{"entity": " "}, {"asset_owner": None}, {"start": date(2027, 1, 1)}])
def test_filters_are_mandatory(change):
    values = {
        "start": date(2026, 1, 1), "end": date(2026, 3, 31),
        "entity": "E", "transaction_type": "T", "asset_owner": "O",
    }
    with pytest.raises(ValueError):
        Filters(**{**values, **change})


def test_curve_points_must_be_benchmark_buckets():
    frame, _ = synthetic.transactions(20)
    with pytest.raises(ValueError, match="not benchmark buckets"):
        pipeline.run(frame, {4: 4.0, 6: 4.5}, SETTINGS)
