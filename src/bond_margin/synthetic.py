"""Invented transactions with known defects, for tests and benchmarks."""

from datetime import date, timedelta

import numpy as np
import pandas as pd

CURVE = {0.5: 3.9, 1: 4.0, 2: 4.1, 3: 4.2, 5: 4.4, 7: 4.6, 10: 4.8, 20: 5.1, 30: 5.2}


def transactions(rows: int, defects: int = 5, seed: int = 0) -> tuple[pd.DataFrame, dict[str, set]]:
    """Return the data and the ids of the rows that were deliberately broken."""
    rng = np.random.default_rng(seed)
    frame = pd.DataFrame(
        {
            "id": np.arange(1, rows + 1),
            "trade_date": [date(2026, 1, 1) + timedelta(days=int(d)) for d in rng.integers(0, 90, rows)],
            "entity": "ENTITY_A",
            "transaction_type": "purchase",
            "asset_owner": "OWNER_A",
            "duration": rng.uniform(0.5, 30, rows).round(2),
            "asset_yield": rng.normal(6.0, 0.4, rows).round(4),
        }
    )
    broken = rng.choice(rows, size=3 * defects, replace=False)
    no_duration, no_yield, wild = broken[:defects], broken[defects : 2 * defects], broken[2 * defects :]
    frame.loc[no_duration, "duration"] = np.nan
    frame.loc[no_yield, "asset_yield"] = np.nan
    frame.loc[wild, "asset_yield"] = 60.0
    ids = frame["id"].to_numpy()
    return frame, {
        "duration": set(ids[no_duration]),
        "asset_yield": set(ids[no_yield]),
        "outlier": set(ids[wild]),
    }
