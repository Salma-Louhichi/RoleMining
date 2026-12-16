import pandas as pd
import pytest

from roleminer.matrix import build_matrix, load_grants_csv


def test_shape_and_binary_values():
    grants = pd.DataFrame({
        "username": ["a", "a", "b", "c"],
        "permission_code": ["P1", "P2", "P2", "P3"],
    })
    m = build_matrix(grants)
    assert m.shape == (3, 3)
    assert list(m.index) == ["a", "b", "c"]
    assert list(m.columns) == ["P1", "P2", "P3"]
    assert m.dtypes.eq(bool).all()
    assert m.loc["a"].tolist() == [True, True, False]


def test_duplicate_grants_are_clipped_to_one():
    grants = pd.DataFrame({"username": ["a", "a", "a"], "permission_code": ["P1", "P1", "P2"]})
    m = build_matrix(grants)
    assert m.to_numpy().sum() == 2


def test_blank_and_missing_values_are_dropped():
    grants = pd.DataFrame({"username": ["a", "", None, "b"],
                           "permission_code": ["P1", "P2", "P3", " "]})
    m = build_matrix(grants)
    assert m.shape == (1, 1)


def test_missing_columns_raise():
    with pytest.raises(ValueError, match="missing columns"):
        build_matrix(pd.DataFrame({"user": ["a"], "permission_code": ["P1"]}))


def test_load_csv_normalizes_headers_and_whitespace(tmp_path):
    path = tmp_path / "grants.csv"
    path.write_text(" Username ,Permission_Code,job_title\n alice , ERP.gl.read ,Accountant\n")
    df = load_grants_csv(path)
    assert df.iloc[0]["username"] == "alice"
    assert df.iloc[0]["permission_code"] == "ERP.gl.read"


def test_load_csv_requires_columns(tmp_path):
    path = tmp_path / "bad.csv"
    path.write_text("user,perm\na,b\n")
    with pytest.raises(ValueError, match="missing CSV columns"):
        load_grants_csv(path)
