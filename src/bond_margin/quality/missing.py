"""Missing-value check. Reports failing rows by key; it never drops them."""

import pandas as pd


def missing_values(frame: pd.DataFrame, columns: list[str], key: str = "id") -> pd.DataFrame:
    """One row per missing value, with the columns id and column."""
    found = [pd.DataFrame({"id": frame.loc[frame[c].isna(), key], "column": c}) for c in columns]
    return pd.concat(found, ignore_index=True)
