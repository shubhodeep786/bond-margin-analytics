import math

import pandas as pd
import pytest

from bond_margin.curves.interpolate import benchmark_at

CURVE = {1: 4.0, 3: 5.0, 5: 5.5}


def at(*durations):
    return benchmark_at(pd.Series(durations, dtype=float), CURVE, max_extrapolation=2)


def test_observed_and_interpolated():
    out = at(1, 2, 4)
    assert list(out["benchmark_yield"]) == [4.0, 4.5, 5.25]
    assert list(out["curve_source"]) == ["observed", "interpolated", "interpolated"]


def test_extrapolation_extends_the_end_segments_and_is_marked():
    out = at(0.5, 7)
    assert list(out["benchmark_yield"]) == [3.75, 6.0]
    assert list(out["curve_source"]) == ["extrapolated", "extrapolated"]


def test_too_far_and_missing_get_no_value():
    out = at(8, float("nan"))
    assert all(math.isnan(v) for v in out["benchmark_yield"])
    assert list(out["curve_source"]) == ["out_of_range", "no_duration"]


def test_gaps_in_the_curve_are_skipped():
    out = benchmark_at(pd.Series([2.0]), {1: 4.0, 2: None, 3: 5.0}, 1)
    assert out["benchmark_yield"].iloc[0] == 4.5


def test_one_point_is_not_a_curve():
    with pytest.raises(ValueError):
        benchmark_at(pd.Series([1.0]), {1: 4.0}, 1)
