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


# -- writing -------------------------------------------------------------------------------------

def reset_all(conn: Connection) -> None:
    """Delete every row (children first). Used by `generate`, which rebuilds the whole company."""
    for table in ("CandidateRoleMembers", "CandidateRolePermissions", "CandidateRoles",
                  "MiningRuns", "SodRules", "UserPermissions", "Users", "Permissions"):
        conn.execute(text(f"DELETE FROM [{table}]"))


def ensure_permissions(conn: Connection, permissions: pd.DataFrame) -> dict[str, int]:
    """Insert permissions whose code is not there yet; return code -> id for all of them."""
    existing = _id_map(conn, "SELECT Code, Id FROM Permissions")
    new = permissions[~permissions["code"].isin(existing)]
    insert_rows(conn, "Permissions", ["Code", "Application", "RiskLevel"],
                new[["code", "application", "risk_level"]].itertuples(index=False, name=None))
    return _id_map(conn, "SELECT Code, Id FROM Permissions")


def insert_users_and_grants(conn: Connection, users: pd.DataFrame, grants: pd.DataFrame,
                            perm_ids: dict[str, int], source: str) -> dict[str, int]:
    true_roles = users["true_role"] if "true_role" in users else pd.Series([None] * len(users))
    insert_rows(conn, "Users", ["Username", "Department", "JobTitle", "Source", "TrueRole"],
                [(u, d, j, source, None if pd.isna(t) else t) for u, d, j, t in
                 zip(users["username"], users["department"], users["job_title"], true_roles,
                     strict=True)])
    user_ids = _id_map(conn, "SELECT Username, Id FROM Users WHERE Source = :source",
                       {"source": source})
    pairs = grants[["username", "permission_code"]].drop_duplicates()
    insert_rows(conn, "UserPermissions", ["UserId", "PermissionId"],
                [(user_ids[u], perm_ids[p]) for u, p in pairs.itertuples(index=False)])
    return user_ids


def write_dataset(engine: Engine, ds: Dataset) -> dict[str, int]:
    """Replace everything in the database with a generated dataset (incl. the SoD rules)."""
    with engine.begin() as conn:
        reset_all(conn)
        perm_ids = ensure_permissions(conn, ds.permissions)
        insert_users_and_grants(conn, ds.users, ds.grants, perm_ids, "synthetic")
        insert_rows(conn, "SodRules", ["Name", "PermissionAId", "PermissionBId", "Severity"],
                    [(r.name, perm_ids[r.permission_a], perm_ids[r.permission_b], r.severity)
                     for r in ds.sod_rules.itertuples(index=False)])
        counts = {t: conn.execute(text(f"SELECT COUNT(*) FROM [{t}]")).scalar_one()
                  for t in ("Users", "Permissions", "UserPermissions", "SodRules")}
    return counts


def replace_source(engine: Engine, users: pd.DataFrame, grants: pd.DataFrame,
                   permissions: pd.DataFrame, source: str) -> dict[str, int]:
    """Replace the users of one source (e.g. 'keycloak'), leaving other sources alone."""
    with engine.begin() as conn:
        ids = "SELECT Id FROM Users WHERE Source = :source"
        conn.execute(text(f"DELETE FROM CandidateRoleMembers WHERE UserId IN ({ids})"),
                     {"source": source})
        conn.execute(text(f"DELETE FROM UserPermissions WHERE UserId IN ({ids})"),
                     {"source": source})
        conn.execute(text("DELETE FROM Users WHERE Source = :source"), {"source": source})
        perm_ids = ensure_permissions(conn, permissions)
        user_ids = insert_users_and_grants(conn, users, grants, perm_ids, source)
    return {"users": len(user_ids), "grants": len(grants.drop_duplicates())}


def write_mining_result(engine: Engine, result: MiningResult) -> int:
    """Store a run, its candidate roles, their permissions (with support) and members."""
    with engine.begin() as conn:
        perm_ids = _id_map(conn, "SELECT Code, Id FROM Permissions")
        user_ids = _id_map(conn, "SELECT Username, Id FROM Users")
        run_id = conn.execute(text(
            "INSERT INTO MiningRuns (Algorithm, ParamsJson, RoleCount, Silhouette, Coverage, "
            "DirectGrants, Ari) OUTPUT INSERTED.Id "
            "VALUES (:alg, :params, :roles, :sil, :cov, :direct, :ari)"), {
            "alg": result.algorithm,
            "params": json.dumps(result.params),
            "roles": result.role_count,
            "sil": result.silhouette,
            "cov": result.coverage,
            "direct": result.direct_grants,
            "ari": result.ari,
        }).scalar_one()
        for role in result.roles:
            role_id = conn.execute(text(
                "INSERT INTO CandidateRoles (RunId, Name, MemberCount) OUTPUT INSERTED.Id "
                "VALUES (:run, :name, :count)"),
                {"run": run_id, "name": role.name, "count": len(role.members)}).scalar_one()
            insert_rows(conn, "CandidateRolePermissions", ["RoleId", "PermissionId", "Support"],
                        [(role_id, perm_ids[c], s) for c, s in role.permissions.items()])
            insert_rows(conn, "CandidateRoleMembers", ["RoleId", "UserId"],
                        [(role_id, user_ids[str(m)]) for m in role.members])
    return int(run_id)


# -- reading -------------------------------------------------------------------------------------

def load_grants(engine: Engine, source: str | None = "synthetic") -> pd.DataFrame:
    sql = ("SELECT u.Username AS username, u.JobTitle AS job_title, u.TrueRole AS true_role, "
           "p.Code AS permission_code FROM UserPermissions up "
           "JOIN Users u ON u.Id = up.UserId JOIN Permissions p ON p.Id = up.PermissionId")
    params = {}
    if source:
        sql += " WHERE u.Source = :source"
        params["source"] = source
    with engine.connect() as conn:
        return pd.read_sql(text(sql), conn, params=params)


def load_sod_rules(engine: Engine) -> pd.DataFrame:
    sql = ("SELECT r.Name AS name, a.Code AS permission_a, b.Code AS permission_b, "
           "r.Severity AS severity FROM SodRules r "
           "JOIN Permissions a ON a.Id = r.PermissionAId "
           "JOIN Permissions b ON b.Id = r.PermissionBId")
    with engine.connect() as conn:
        return pd.read_sql(text(sql), conn)
