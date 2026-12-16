"""Role mining: Jaccard distance, clustering, cluster -> candidate role, quality metrics."""

from __future__ import annotations

import warnings
from collections import Counter
from dataclasses import dataclass, field

import numpy as np
import pandas as pd
from sklearn.cluster import DBSCAN, AgglomerativeClustering
from sklearn.metrics import adjusted_rand_score, pairwise_distances, silhouette_score

NOISE_LABEL = -1


@dataclass
class CandidateRole:
    number: int  # 1-based, roles sorted by size
    name: str
    members: list[str]
    permissions: dict[str, float]  # permission code -> support (share of members holding it)


@dataclass
class MiningResult:
    algorithm: str
    params: dict
    labels: pd.Series  # username -> cluster label (-1 = outlier, DBSCAN only)
    roles: list[CandidateRole]
    silhouette: float
    coverage: float
    direct_grants: int
    total_grants: int
    ari: float | None = None
    silhouette_curve: dict[int, float] = field(default_factory=dict)

    @property
    def role_count(self) -> int:
        return len(self.roles)

    @property
    def outliers(self) -> list[str]:
        return list(self.labels[self.labels == NOISE_LABEL].index)

    def summary(self) -> dict:
        return {
            "algorithm": self.algorithm,
            "params": self.params,
            "role_count": self.role_count,
            "silhouette": round(self.silhouette, 4),
            "coverage": round(self.coverage, 4),
            "direct_grants": self.direct_grants,
            "total_grants": self.total_grants,
            "ari": None if self.ari is None else round(self.ari, 4),
            "outliers": len(self.outliers),
        }


def jaccard_distances(matrix: pd.DataFrame) -> np.ndarray:
    """Pairwise Jaccard distances between users (rows). Shared absences are ignored, which is
    what we want for sparse access data."""
    data = matrix.to_numpy(dtype=bool)
    with warnings.catch_warnings():
        # all-zero rows only exist in hand-made tests; their distance is defined as 0
        warnings.simplefilter("ignore", category=RuntimeWarning)
        dist = pairwise_distances(data, metric="jaccard")
    return np.nan_to_num(dist, nan=0.0)


class RoleMiner:
    """Mines candidate roles from a binary user x permission matrix."""

    def __init__(self, threshold: float = 0.8) -> None:
        if not 0.0 < threshold <= 1.0:
            raise ValueError("threshold must be in (0, 1]")
        self.threshold = threshold

    # -- clustering ---------------------------------------------------------------------------

    @staticmethod
    def agglomerative_labels(distances: np.ndarray, k: int) -> np.ndarray:
        model = AgglomerativeClustering(n_clusters=k, metric="precomputed", linkage="average")
        return model.fit_predict(distances)

    @staticmethod
    def silhouette(distances: np.ndarray, labels: np.ndarray) -> float:
        mask = labels != NOISE_LABEL
        if len(set(labels[mask])) < 2 or len(set(labels[mask])) >= mask.sum():
            return 0.0
        return float(silhouette_score(distances[np.ix_(mask, mask)], labels[mask],
                                      metric="precomputed"))

    def sweep_k(self, distances: np.ndarray, k_min: int, k_max: int) -> dict[int, float]:
        """Silhouette score for each k in [k_min, k_max] (clamped to what the data allows)."""
        n = distances.shape[0]
        k_min, k_max = max(2, k_min), min(k_max, n - 1)
        if k_min > k_max:
            raise ValueError(f"need at least {k_min + 1} users to try k={k_min}")
        return {k: self.silhouette(distances, self.agglomerative_labels(distances, k))
                for k in range(k_min, k_max + 1)}

    # -- full runs ----------------------------------------------------------------------------

    def mine_agglomerative(self, matrix: pd.DataFrame, k_min: int = 4, k_max: int = 15,
                           k: int | None = None, job_titles: pd.Series | None = None,
                           true_roles: pd.Series | None = None) -> MiningResult:
        distances = jaccard_distances(matrix)
        curve: dict[int, float] = {}
        if k is None:
            curve = self.sweep_k(distances, k_min, k_max)
            # best silhouette; ties go to the smaller k (fewer roles is easier to govern)
            k = max(curve, key=lambda kk: (round(curve[kk], 10), -kk))
        labels = self.agglomerative_labels(distances, k)
        params = {"k": int(k), "k_min": k_min, "k_max": k_max, "threshold": self.threshold,
                  "linkage": "average", "metric": "jaccard"}
        return self._result("agglomerative-jaccard", params, matrix, distances, labels,
                            job_titles, true_roles, curve)

    def mine_dbscan(self, matrix: pd.DataFrame, eps: float = 0.3, min_samples: int = 5,
                    job_titles: pd.Series | None = None,
                    true_roles: pd.Series | None = None) -> MiningResult:
        distances = jaccard_distances(matrix)
        labels = DBSCAN(eps=eps, min_samples=min_samples, metric="precomputed").fit_predict(
            distances)
        params = {"eps": eps, "min_samples": min_samples, "threshold": self.threshold,
                  "metric": "jaccard"}
        return self._result("dbscan-jaccard", params, matrix, distances, labels, job_titles,
                            true_roles, {})

    # -- cluster -> role, metrics ---------------------------------------------------------------

    def extract_roles(self, matrix: pd.DataFrame, labels: np.ndarray,
                      job_titles: pd.Series | None = None) -> tuple[list[CandidateRole],
                                                                   dict[int, int]]:
        """A permission belongs to a role when >= threshold of the cluster's members hold it.
        Returns the roles (largest first) and a map cluster label -> role number."""
        clusters = [c for c in pd.unique(labels) if c != NOISE_LABEL]
        clusters.sort(key=lambda c: (-int((labels == c).sum()), int(c)))
        roles: list[CandidateRole] = []
        number_of: dict[int, int] = {}
        for number, cluster in enumerate(clusters, start=1):
            members_mask = labels == cluster
            members = list(matrix.index[members_mask])
            support = matrix[members_mask].mean(axis=0)
            perms = {str(code): round(float(s), 4) for code, s in support.items()
                     if s >= self.threshold - 1e-9}
            title = "role"
            if job_titles is not None:
                titles = job_titles.reindex(members).dropna()
                if not titles.empty:
                    title = Counter(titles).most_common(1)[0][0]
            name = f"{title} (role {number})"
            roles.append(CandidateRole(number, name, members, perms))
            number_of[int(cluster)] = number
        return roles, number_of

    @staticmethod
    def coverage(matrix: pd.DataFrame, labels: np.ndarray, roles: list[CandidateRole],
                 number_of: dict[int, int]) -> tuple[float, int, int]:
        """(coverage, direct_grants, total_grants). A grant is explained when it is part of the
        role of the user's own cluster; everything else is a direct grant (incl. outliers)."""
        role_perms = {r.number: set(r.permissions) for r in roles}
        cols = np.array(matrix.columns)
        data = matrix.to_numpy(dtype=bool)
        explained = 0
        total = int(data.sum())
        for row, label in zip(data, labels, strict=True):
            if label == NOISE_LABEL:
                continue
            perms = role_perms[number_of[int(label)]]
            explained += sum(1 for code in cols[row] if code in perms)
        cov = explained / total if total else 0.0
        return cov, total - explained, total

    def _result(self, algorithm: str, params: dict, matrix: pd.DataFrame,
                distances: np.ndarray, labels: np.ndarray, job_titles: pd.Series | None,
                true_roles: pd.Series | None, curve: dict[int, float]) -> MiningResult:
        roles, number_of = self.extract_roles(matrix, labels, job_titles)
        cov, direct, total = self.coverage(matrix, labels, roles, number_of)
        ari = None
        if true_roles is not None:
            truth = true_roles.reindex(matrix.index)
            if truth.notna().all():
                ari = float(adjusted_rand_score(truth.to_numpy(), labels))
        return MiningResult(
            algorithm=algorithm,
            params=params,
            labels=pd.Series(labels, index=matrix.index, name="cluster"),
            roles=roles,
            silhouette=self.silhouette(distances, labels),
            coverage=cov,
            direct_grants=direct,
            total_grants=total,
            ari=ari,
            silhouette_curve=curve,
        )


def confusion_table(result: MiningResult, true_roles: pd.Series) -> pd.DataFrame:
    """True role (rows) x proposed role (columns), counts of users."""
    names = {}
    for role in result.roles:
        for member in role.members:
            names[member] = role.name
    proposed = pd.Series({u: names.get(u, "outlier") for u in result.labels.index})
    truth = true_roles.reindex(proposed.index)
    return pd.crosstab(truth.rename("true_role"), proposed.rename("proposed_role"))


def toxic_roles(roles: list[CandidateRole], sod_rules: pd.DataFrame) -> dict[str, list[str]]:
    """Proposed roles that contain both sides of an SoD rule (role name -> rule names).
    The API runs the authoritative version of this check; this one is for reports."""
    out: dict[str, list[str]] = {}
    for role in roles:
        hits = [r["name"] for _, r in sod_rules.iterrows()
                if r["permission_a"] in role.permissions and r["permission_b"] in role.permissions]
        if hits:
            out[role.name] = hits
    return out
