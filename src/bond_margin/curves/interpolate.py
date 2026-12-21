"""Fill a benchmark yield curve at any duration."""

import numpy as np
import pandas as pd


def benchmark_at(durations: pd.Series, curve: dict[float, float], max_extrapolation: float) -> pd.DataFrame:
    """Return benchmark yield and how it was obtained, one row per duration.

    Inside the known points the curve is linear between neighbours. Outside them the last segment
    is extended and marked "extrapolated". Beyond max_extrapolation years, no value is given.
    """
    points = sorted((float(x), float(y)) for x, y in curve.items() if y is not None and not pd.isna(y))
    if len(points) < 2:
        raise ValueError("a curve needs at least two known points")
    x = np.array([p[0] for p in points])
    y = np.array([p[1] for p in points])
    wanted = durations.to_numpy(dtype=float)

    value = np.interp(wanted, x, y)
    low, high = wanted < x[0], wanted > x[-1]
    value[low] = y[0] + (wanted[low] - x[0]) * (y[1] - y[0]) / (x[1] - x[0])
    value[high] = y[-1] + (wanted[high] - x[-1]) * (y[-1] - y[-2]) / (x[-1] - x[-2])

    source = np.full(len(wanted), "interpolated", dtype=object)
    source[np.isin(wanted, x)] = "observed"
    source[low | high] = "extrapolated"
    too_far = (wanted < x[0] - max_extrapolation) | (wanted > x[-1] + max_extrapolation)
    source[too_far] = "out_of_range"
    source[np.isnan(wanted)] = "no_duration"
    value[too_far | np.isnan(wanted)] = np.nan
    return pd.DataFrame({"benchmark_yield": value, "curve_source": source}, index=durations.index)
