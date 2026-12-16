"""Read a Keycloak realm export and turn it into users, permissions and grants.

Supports both export layouts:
  * `--users realm_file`: one `<realm>-realm.json` with a top-level `users` array
  * `--users different_files` / `same_file`: extra `<realm>-users-N.json` files with `users`

Realm roles become `KC.<realm>.<role>`, client roles become `KC.<clientId>.<role>`.
Keycloak's built-in roles (default-roles-*, offline_access, uma_authorization) are skipped.
Group membership is not expanded (role grants via groups are out of scope for this import).
"""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

BUILTIN_ROLES = {"offline_access", "uma_authorization"}
HIGH_RISK_WORDS = ("admin", "manage", "delete", "approve")


def _risk(role: str) -> int:
    return 3 if any(w in role.lower() for w in HIGH_RISK_WORDS) else 1


def _attr(user: dict, *names: str, default: str = "unknown") -> str:
    attrs = user.get("attributes") or {}
    for name in names:
        value = attrs.get(name)
        if isinstance(value, list) and value:
            return str(value[0])
        if isinstance(value, str) and value:
            return value
    return default


def load_export(path: str | Path) -> dict:
    """Load a realm export from a JSON file, or a directory holding realm + users files."""
    path = Path(path)
    if path.is_file():
        return json.loads(path.read_text(encoding="utf-8"))
    realm_files = sorted(path.glob("*-realm.json"))
    if not realm_files:
        raise FileNotFoundError(f"no *-realm.json in {path}")
    realm = json.loads(realm_files[0].read_text(encoding="utf-8"))
    users = list(realm.get("users") or [])
    for users_file in sorted(path.glob("*-users-*.json")):
        users += json.loads(users_file.read_text(encoding="utf-8")).get("users") or []
    realm["users"] = users
    return realm


def parse_realm(realm: dict) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Returns (users, grants, permissions) DataFrames in the generator's column layout."""
    realm_name = realm.get("realm") or "realm"
    builtin = BUILTIN_ROLES | {f"default-roles-{realm_name}"}
    users, grants = [], []
    for u in realm.get("users") or []:
        username = u.get("username")
        if not username or username.startswith("service-account-"):
            continue
        users.append({
            "username": username,
            "department": _attr(u, "department", "dept"),
            "job_title": _attr(u, "jobTitle", "job_title", "title"),
            "true_role": None,
        })
        for role in u.get("realmRoles") or []:
            if role not in builtin:
                grants.append((username, f"KC.{realm_name}.{role}"))
        for client, roles in (u.get("clientRoles") or {}).items():
            for role in roles:
                grants.append((username, f"KC.{client}.{role}"))
    grants_df = pd.DataFrame(grants, columns=["username", "permission_code"]).drop_duplicates()
    codes = sorted(set(grants_df["permission_code"]))
    perms_df = pd.DataFrame({
        "code": codes,
        "application": [".".join(c.split(".")[:2]) for c in codes],
        "risk_level": [_risk(c.rsplit(".", 1)[-1]) for c in codes],
    })
    return pd.DataFrame(users, columns=["username", "department", "job_title", "true_role"]), \
        grants_df, perms_df
