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
