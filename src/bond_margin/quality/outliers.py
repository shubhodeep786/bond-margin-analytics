"""Outlier check using the median absolute deviation, which the outliers themselves barely move."""

import pandas as pd


def outliers(frame: pd.DataFrame, column: str, threshold: float, key: str = "id") -> pd.DataFrame:
    values = frame[column]
    deviation = (values - values.median()).abs()
    mad = deviation.median()
    if not mad > 0:  # empty, all missing, or at least half the values identical
        flagged = deviation > 0
    else:
        flagged = 0.6745 * deviation / mad > threshold
    return pd.DataFrame({"id": frame.loc[flagged, key], "column": column}).reset_index(drop=True)
