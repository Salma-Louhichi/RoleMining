import numpy as np
import pandas as pd
import pytest

from roleminer.generator import DatasetGenerator, GeneratorConfig
from roleminer.matrix import build_matrix
from roleminer.mining import RoleMiner, confusion_table, jaccard_distances, toxic_roles


def _mine(cfg: GeneratorConfig):
    ds = DatasetGenerator(cfg).generate()
    users = ds.users.set_index("username")
    result = RoleMiner(threshold=0.8).mine_agglomerative(
        build_matrix(ds.grants), k_min=4, k_max=15,
        job_titles=users["job_title"], true_roles=users["true_role"])
    return ds, result


@pytest.fixture(scope="module")
def noisy():
    return _mine(GeneratorConfig())


def test_clean_data_recovers_true_roles_exactly():
    ds, result = _mine(GeneratorConfig.clean())
    assert result.params["k"] == 8
    assert result.ari == pytest.approx(1.0)
    assert result.coverage == pytest.approx(1.0)
    assert result.direct_grants == 0
    assert result.silhouette == pytest.approx(1.0)


def test_noisy_data_recovers_roles_well(noisy):
    _, result = noisy
    # bounds picked from our own results (ARI 0.965, coverage 0.93 for seed 42), with headroom
    assert result.role_count == 8
    assert result.ari >= 0.9
    assert result.coverage >= 0.9
    assert result.direct_grants == result.total_grants - round(result.coverage *
                                                               result.total_grants)


@pytest.mark.parametrize("seed", [1, 2, 3])
def test_noisy_recovery_is_stable_across_seeds(seed):
    _, result = _mine(GeneratorConfig(seed=seed))
    assert result.ari >= 0.85
    assert result.coverage >= 0.88


def test_roles_are_named_after_majority_job_title(noisy):
    _, result = noisy
    names = {r.name.split(" (role")[0] for r in result.roles}
    assert names == {"Accountant", "AP Clerk", "Finance Manager", "HR Officer", "Sales Rep",
                     "Sales Manager", "Helpdesk", "Sysadmin"}
    assert [len(r.members) for r in result.roles] == sorted(
        (len(r.members) for r in result.roles), reverse=True)


def test_mined_roles_are_not_toxic(noisy):
    ds, result = noisy
    assert toxic_roles(result.roles, ds.sod_rules) == {}


def test_confusion_table_is_mostly_diagonal(noisy):
    ds, result = noisy
    table = confusion_table(result, ds.users.set_index("username")["true_role"])
    assert table.to_numpy().sum() == 500
    assert table.max(axis=1).sum() / 500 >= 0.95


# -- threshold logic on a hand-written 6-user example ----------------------------------------------

HAND = pd.DataFrame(
    # 3 "finance" users and 3 "sales" users; P_RARE is held by 2/3 finance users only
    [[1, 1, 1, 0, 0], [1, 1, 1, 0, 0], [1, 1, 0, 0, 0],
     [0, 0, 0, 1, 1], [0, 0, 0, 1, 1], [0, 0, 0, 1, 1]],
    index=[f"u{i}" for i in range(6)],
    columns=["P_GL", "P_INV", "P_RARE", "P_CRM", "P_DEAL"],
).astype(bool)


def test_threshold_keeps_only_common_permissions():
    labels = np.array([0, 0, 0, 1, 1, 1])
    roles, number_of = RoleMiner(threshold=0.8).extract_roles(HAND, labels)
    by_perms = {frozenset(r.permissions) for r in roles}
    assert by_perms == {frozenset({"P_GL", "P_INV"}), frozenset({"P_CRM", "P_DEAL"})}
    cov, direct, total = RoleMiner.coverage(HAND, labels, roles, number_of)
    assert (direct, total) == (2, 14)  # the two P_RARE grants are direct grants
    assert cov == pytest.approx(12 / 14)


def test_lower_threshold_pulls_permission_into_role():
    labels = np.array([0, 0, 0, 1, 1, 1])
    roles, _ = RoleMiner(threshold=0.6).extract_roles(HAND, labels)
    finance = next(r for r in roles if "P_GL" in r.permissions)
    assert finance.permissions["P_RARE"] == pytest.approx(2 / 3, abs=1e-3)


def test_hand_example_is_clustered_into_two_groups():
    result = RoleMiner().mine_agglomerative(HAND, k=2)
    assert result.labels.iloc[:3].nunique() == 1
    assert result.labels.iloc[3:].nunique() == 1
    assert result.labels.iloc[0] != result.labels.iloc[3]


def test_jaccard_ignores_shared_absences():
    d = jaccard_distances(HAND)
    assert d[0, 1] == 0.0
    assert d[0, 2] == pytest.approx(1 / 3)
    assert d[0, 3] == 1.0


def test_dbscan_marks_outliers_as_direct_grants():
    matrix = pd.concat([HAND, pd.DataFrame([[0, 1, 1, 1, 0]], index=["odd"],
                                           columns=HAND.columns).astype(bool)])
    result = RoleMiner().mine_dbscan(matrix, eps=0.4, min_samples=2)
    assert result.outliers == ["odd"]
    assert result.direct_grants >= 3


def test_invalid_threshold():
    with pytest.raises(ValueError):
        RoleMiner(threshold=0)
