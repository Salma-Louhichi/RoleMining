"""Turn "who has which permission" rows into a binary user x permission matrix."""

from __future__ import annotations

from pathlib import Path

import pandas as pd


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
