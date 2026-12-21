"""Mandatory extraction filters."""

from dataclasses import asdict, dataclass
from datetime import date
from pathlib import Path

import pandas as pd
from psycopg import Connection

QUERY = Path(__file__).parents[3] / "sql" / "extract.sql"


@dataclass(frozen=True)
class Filters:
    start: date
    end: date
    entity: str
    transaction_type: str
    asset_owner: str

    def __post_init__(self):
        for name, value in asdict(self).items():
            if value is None or (isinstance(value, str) and not value.strip()):
                raise ValueError(f"filter {name} is required")
        if self.start > self.end:
            raise ValueError("start date is after end date")


def extract(conn: Connection, filters: Filters) -> pd.DataFrame:
    with conn.cursor() as cursor:
        cursor.execute(QUERY.read_text(), asdict(filters))
        return pd.DataFrame(cursor.fetchall(), columns=[c.name for c in cursor.description])
