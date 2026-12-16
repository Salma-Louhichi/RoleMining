"""Turn "who has which permission" rows into a binary user x permission matrix."""

from __future__ import annotations

from pathlib import Path

import pandas as pd

REQUIRED_CSV_COLUMNS = ("username", "permission_code")


def build_matrix(grants: pd.DataFrame, user_col: str = "username",
                 perm_col: str = "permission_code") -> pd.DataFrame:
    """Binary (bool) matrix: one row per user, one column per permission.

    Duplicate grants are harmless (clipped to 1); blank values are dropped.
    """
    missing = {user_col, perm_col} - set(grants.columns)
    if missing:
        raise ValueError(f"grants is missing columns {sorted(missing)}")
    df = grants[[user_col, perm_col]].dropna()
    df = df[(df[user_col].astype(str).str.strip() != "")
            & (df[perm_col].astype(str).str.strip() != "")]
    if df.empty:
        raise ValueError("no grants to build a matrix from")
    matrix = pd.crosstab(df[user_col], df[perm_col]).clip(upper=1).astype(bool)
    matrix.index.name = user_col
    matrix.columns.name = perm_col
    return matrix


def load_grants_csv(path: str | Path) -> pd.DataFrame:
    """Read grants from CSV: username, permission_code [, department, job_title, true_role]."""
    df = pd.read_csv(path, dtype=str)
    df.columns = [c.strip().lower() for c in df.columns]
    missing = set(REQUIRED_CSV_COLUMNS) - set(df.columns)
    if missing:
        raise ValueError(f"{path}: missing CSV columns {sorted(missing)}")
    for col in df.columns:
        df[col] = df[col].str.strip()
    return df.dropna(subset=list(REQUIRED_CSV_COLUMNS))
