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
