"""Synthetic identity dataset with known true roles, realistic noise and planted SoD conflicts."""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from roleminer.catalog import PERMISSIONS, ROLES, SOD_RULES, RoleDef, SodRuleDef

FIRST_NAMES = (
    "adam", "amira", "ben", "chloe", "david", "elena", "farid", "grace", "hugo", "ines",
    "jules", "karim", "lea", "malik", "nadia", "omar", "paula", "rania", "sami", "tom",
    "yasmine", "zoe", "wafa", "lucas", "sara",
)
LAST_NAMES = (
    "martin", "bernard", "dubois", "thomas", "robert", "richard", "petit", "durand", "leroy",
    "moreau", "simon", "laurent", "lefebvre", "michel", "garcia", "ben-ali", "trabelsi",
    "haddad", "mansour", "roux", "fournier", "girard", "bonnet", "dupont", "lambert",
)


@dataclass(frozen=True)
class GeneratorConfig:
    users: int = 500
    seed: int = 42
    extra_rate: float = 0.05  # extra random grants, as a share of all true grants
    missing_rate: float = 0.03  # probability that each true grant is missing
    second_role_rate: float = 0.04  # share of users who also hold a second role
    sod_conflicts: int = 10  # users with a deliberately planted SoD violation

    def __post_init__(self) -> None:
        if self.users < 1:
            raise ValueError("users must be >= 1")
        for name in ("extra_rate", "missing_rate", "second_role_rate"):
            value = getattr(self, name)
            if not 0.0 <= value < 1.0:
                raise ValueError(f"{name} must be in [0, 1)")
        if not 0 <= self.sod_conflicts <= self.users:
            raise ValueError("sod_conflicts must be between 0 and users")

    @classmethod
    def clean(cls, users: int = 500, seed: int = 42) -> GeneratorConfig:
        """No noise at all: every user holds exactly the permissions of one role."""
        return cls(users=users, seed=seed, extra_rate=0.0, missing_rate=0.0,
                   second_role_rate=0.0, sod_conflicts=0)


@dataclass
class Dataset:
    users: pd.DataFrame  # username, department, job_title, true_role
    grants: pd.DataFrame  # username, permission_code
    permissions: pd.DataFrame  # code, application, risk_level
    sod_rules: pd.DataFrame  # name, permission_a, permission_b, severity
    planted_sod_users: list[str]
    stats: dict[str, int] = field(default_factory=dict)


class DatasetGenerator:
    """Builds a fake company. The same config (including seed) always gives the same dataset."""

    def __init__(self, config: GeneratorConfig | None = None,
                 roles: tuple[RoleDef, ...] = ROLES,
                 sod_rules: tuple[SodRuleDef, ...] = SOD_RULES) -> None:
        self.config = config or GeneratorConfig()
        self.roles = roles
        self.sod_rules = sod_rules
        self.rng = np.random.default_rng(self.config.seed)
        self._all_codes = sorted(p.code for p in PERMISSIONS)

    # -- public -------------------------------------------------------------------------------

    def generate(self) -> Dataset:
        cfg = self.config
        weights = np.array([r.weight for r in self.roles])
        primary = self.rng.choice(len(self.roles), size=cfg.users, p=weights / weights.sum())

        users = []
        held: list[set[str]] = []
        second_roles = 0
        for i, role_idx in enumerate(primary):
            role = self.roles[role_idx]
            perms = set(role.permissions)
            if self.rng.random() < cfg.second_role_rate:
                other = self.rng.choice([j for j in range(len(self.roles)) if j != role_idx])
                extra_role = self.roles[other]
                # a second role must not make the user toxic by itself
                if not self._violates(perms | extra_role.permissions):
                    perms |= extra_role.permissions
                    second_roles += 1
            users.append({
                "username": self._username(i),
                "department": role.department,
                "job_title": role.name,
                "true_role": role.name,
            })
            held.append(perms)
        base_grants = sum(len(p) for p in held)

        missing = self._drop_missing(held)
        extra = self._add_extra(held, round(cfg.extra_rate * base_grants))
        planted = self._plant_conflicts(held, users)

        grants = pd.DataFrame(
            [(u["username"], code) for u, perms in zip(users, held, strict=True)
             for code in sorted(perms)],
            columns=["username", "permission_code"],
        )
        permissions = pd.DataFrame(
            [(p.code, p.application, p.risk_level) for p in PERMISSIONS],
            columns=["code", "application", "risk_level"],
        )
        sod = pd.DataFrame(
            [(r.name, r.permission_a, r.permission_b, r.severity) for r in self.sod_rules],
            columns=["name", "permission_a", "permission_b", "severity"],
        )
        stats = {
            "base_grants": base_grants,
            "missing_grants": missing,
            "extra_grants": extra,
            "second_role_users": second_roles,
            "planted_sod_users": len(planted),
            "total_grants": len(grants),
        }
        return Dataset(pd.DataFrame(users), grants, permissions, sod, planted, stats)

    # -- noise --------------------------------------------------------------------------------

    def _drop_missing(self, held: list[set[str]]) -> int:
        dropped = 0
        if self.config.missing_rate == 0:
            return 0
        for perms in held:
            for code in sorted(perms):
                if len(perms) > 1 and self.rng.random() < self.config.missing_rate:
                    perms.discard(code)
                    dropped += 1
        return dropped

    def _add_extra(self, held: list[set[str]], n_extra: int) -> int:
        """Privilege creep: random leftover grants. Never creates an SoD conflict by accident,
        so that the only violations in the data are the planted ones."""
        added = 0
        attempts = 0
        while added < n_extra and attempts < n_extra * 50:
            attempts += 1
            u = int(self.rng.integers(len(held)))
            code = self._all_codes[int(self.rng.integers(len(self._all_codes)))]
            if code in held[u] or self._violates(held[u] | {code}):
                continue
            held[u].add(code)
            added += 1
        return added

    def _plant_conflicts(self, held: list[set[str]], users: list[dict]) -> list[str]:
        n = self.config.sod_conflicts
        if n == 0:
            return []
        candidates = [i for i, perms in enumerate(held)
                      if any(r.permission_a in perms or r.permission_b in perms
                             for r in self.sod_rules)]
        order = list(self.rng.permutation(candidates))
        rest = [i for i in self.rng.permutation(len(held)) if i not in set(candidates)]
        planted: list[str] = []
        for u in (order + rest)[:n]:
            perms = held[u]
            options = [r for r in self.sod_rules
                       if r.permission_a in perms or r.permission_b in perms]
            if options:
                rule = options[int(self.rng.integers(len(options)))]
                perms |= {rule.permission_a, rule.permission_b}
            else:
                rule = self.sod_rules[int(self.rng.integers(len(self.sod_rules)))]
                perms |= {rule.permission_a, rule.permission_b}
            planted.append(users[u]["username"])
        return planted

    # -- helpers ------------------------------------------------------------------------------

    def _violates(self, perms: set[str] | frozenset[str]) -> bool:
        return any(r.permission_a in perms and r.permission_b in perms for r in self.sod_rules)

    def _username(self, i: int) -> str:
        first = FIRST_NAMES[int(self.rng.integers(len(FIRST_NAMES)))]
        last = LAST_NAMES[int(self.rng.integers(len(LAST_NAMES)))]
        return f"{first[0]}{last}{i:04d}"


def violating_users(grants: pd.DataFrame, sod_rules: pd.DataFrame) -> set[str]:
    """Users holding both sides of at least one rule (the detective SoD check, in Pandas)."""
    held = grants.groupby("username")["permission_code"].apply(set)
    out: set[str] = set()
    for _, rule in sod_rules.iterrows():
        for user, perms in held.items():
            if rule["permission_a"] in perms and rule["permission_b"] in perms:
                out.add(str(user))
    return out
