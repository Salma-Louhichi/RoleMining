import json
from pathlib import Path

from roleminer.keycloak_import import load_export, parse_realm

FIXTURE = Path(__file__).parent / "fixtures" / "sample-realm.json"


def test_parse_realm_maps_roles_to_permissions():
    users, grants, perms = parse_realm(load_export(FIXTURE))
    assert list(users["username"]) == ["alice", "bob", "carol"]  # service account skipped
    alice = set(grants[grants["username"] == "alice"]["permission_code"])
    assert alice == {"KC.demo.doctor", "KC.patient-api.records.read",
                     "KC.patient-api.records.write"}
    assert "KC.demo.default-roles-demo" not in set(perms["code"])
    assert "KC.demo.offline_access" not in set(perms["code"])


def test_attributes_and_risk():
    users, _, perms = parse_realm(load_export(FIXTURE))
    alice = users.set_index("username").loc["alice"]
    assert (alice["department"], alice["job_title"]) == ("Cardiology", "Doctor")
    assert users.set_index("username").loc["carol"]["department"] == "unknown"
    risk = perms.set_index("code")["risk_level"]
    assert risk["KC.realm-management.manage-users"] == 3
    assert risk["KC.demo.nurse"] == 1


def test_directory_export_with_separate_user_files(tmp_path):
    realm = json.loads(FIXTURE.read_text())
    users = realm.pop("users")
    (tmp_path / "demo-realm.json").write_text(json.dumps(realm))
    (tmp_path / "demo-users-0.json").write_text(json.dumps({"users": users[:2]}))
    (tmp_path / "demo-users-1.json").write_text(json.dumps({"users": users[2:]}))
    parsed_users, grants, _ = parse_realm(load_export(tmp_path))
    assert len(parsed_users) == 3
    assert len(grants) == 7
