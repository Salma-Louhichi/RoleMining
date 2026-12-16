"""SQL Server I/O with SQLAlchemy + pymssql.

The schema is owned by the C# project (EF Core migrations). This module only reads and writes rows.
"""

from __future__ import annotations

import json
import os
from collections.abc import Iterable, Sequence

import pandas as pd
from sqlalchemy import Connection, Engine, create_engine, text
from sqlalchemy.engine import URL

from roleminer.generator import Dataset
from roleminer.mining import MiningResult

MAX_PARAMS = 2000  # SQL Server allows 2100 parameters per statement


def database_url() -> URL | str:
    if url := os.environ.get("ROLEMINER_DB_URL"):
        return url
    password = os.environ.get("MSSQL_SA_PASSWORD")
    if not password:
        raise RuntimeError("set ROLEMINER_DB_URL or MSSQL_SA_PASSWORD (see .env.example)")
    return URL.create(
        "mssql+pymssql",
        username=os.environ.get("MSSQL_USER", "sa"),
        password=password,
        host=os.environ.get("MSSQL_HOST", "localhost"),
        port=int(os.environ.get("MSSQL_PORT", "1433")),
        database=os.environ.get("MSSQL_DB", "RoleMiner"),
    )


def get_engine(url: URL | str | None = None) -> Engine:
    return create_engine(url or database_url(), pool_pre_ping=True)


def insert_rows(conn: Connection, table: str, columns: Sequence[str],
                rows: Iterable[Sequence]) -> int:
    """Multi-row INSERT in batches that stay under SQL Server's parameter limit."""
    rows = list(rows)
    if not rows:
        return 0
    per_batch = max(1, min(1000, MAX_PARAMS // len(columns)))
    cols = ", ".join(f"[{c}]" for c in columns)
    for start in range(0, len(rows), per_batch):
        batch = rows[start:start + per_batch]
        params: dict[str, object] = {}
        values = []
        for i, row in enumerate(batch):
            names = []
            for j, value in enumerate(row):
                key = f"p{i}_{j}"
                params[key] = value
                names.append(f":{key}")
            values.append(f"({', '.join(names)})")
        conn.execute(text(f"INSERT INTO [{table}] ({cols}) VALUES {', '.join(values)}"), params)
    return len(rows)


def _id_map(conn: Connection, sql: str, params: dict | None = None) -> dict[str, int]:
    return {str(k): int(v) for k, v in conn.execute(text(sql), params or {}).all()}
