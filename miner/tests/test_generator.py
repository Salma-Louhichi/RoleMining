import pandas as pd
import pytest

from roleminer.catalog import BIRTHRIGHT, PERMISSION_CODES, ROLES
from roleminer.generator import DatasetGenerator, GeneratorConfig, violating_users


@pytest.fixture(scope="module")
def dataset():
    return DatasetGenerator(GeneratorConfig()).generate()


def test_same_seed_gives_same_data():
    a = DatasetGenerator(GeneratorConfig(seed=7)).generate()
    b = DatasetGenerator(GeneratorConfig(seed=7)).generate()
    pd.testing.assert_frame_equal(a.users, b.users)
    pd.testing.assert_frame_equal(a.grants, b.grants)
    assert a.planted_sod_users == b.planted_sod_users


def test_different_seed_gives_different_data():
    a = DatasetGenerator(GeneratorConfig(seed=1)).generate()
    b = DatasetGenerator(GeneratorConfig(seed=2)).generate()
    assert not a.grants.equals(b.grants)


def test_shapes_and_unique_usernames(dataset):
    assert len(dataset.users) == 500
    assert dataset.users["username"].is_unique
    assert set(dataset.grants["username"]) == set(dataset.users["username"])
    assert set(dataset.grants["permission_code"]) <= PERMISSION_CODES
    assert not dataset.grants.duplicated().any()


def test_planted_sod_users_really_break_rules(dataset):
    assert len(dataset.planted_sod_users) == 10
    # noise never creates conflicts by accident, so the violators are exactly the planted users
    assert violating_users(dataset.grants, dataset.sod_rules) == set(dataset.planted_sod_users)


def test_noise_rates_within_bounds(dataset):
    s = dataset.stats
    assert 0.015 <= s["missing_grants"] / s["base_grants"] <= 0.045
    assert 0.045 <= s["extra_grants"] / s["base_grants"] <= 0.055
    assert 0 < s["second_role_users"] <= 0.08 * 500


def test_clean_config_has_no_noise():
    ds = DatasetGenerator(GeneratorConfig.clean(users=200)).generate()
    roles = {r.name: r.permissions for r in ROLES}
    held = ds.grants.groupby("username")["permission_code"].apply(frozenset)
    truth = ds.users.set_index("username")["true_role"]
    for user, perms in held.items():
        assert perms == roles[truth[user]]
    assert ds.stats["extra_grants"] == ds.stats["missing_grants"] == 0
    assert violating_users(ds.grants, ds.sod_rules) == set()


def test_everyone_gets_birthright_access_in_clean_data():
    ds = DatasetGenerator(GeneratorConfig.clean(users=50)).generate()
    held = ds.grants.groupby("username")["permission_code"].apply(set)
    assert all(perms >= BIRTHRIGHT for perms in held)


@pytest.mark.parametrize("kwargs", [{"users": 0}, {"extra_rate": 1.5}, {"missing_rate": -0.1},
                                    {"users": 5, "sod_conflicts": 6}])
def test_invalid_config_is_rejected(kwargs):
    with pytest.raises(ValueError):
        GeneratorConfig(**kwargs)
