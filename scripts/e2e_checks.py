"""Assertions run by e2e.sh against a live API (stdlib only, so CI needs nothing extra)."""

import json
import sys
import urllib.request

API = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8080"
failures: list[str] = []


def call(method: str, path: str, body: dict | None = None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(API + path, data=data, method=method,
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        raw = resp.read()
        return resp.status, (json.loads(raw) if raw and raw[:1] in b"[{" else raw.decode())


def check(name: str, ok: bool, detail: object = "") -> None:
    print(f"  [{'ok' if ok else 'FAIL'}] {name} {detail}")
    if not ok:
        failures.append(name)


status, _ = call("GET", "/health")
check("/health is 200", status == 200)

_, summary = call("GET", "/api/reports/summary")
check("500 users loaded", summary["users"] == 500, summary["users"])
check("5 SoD rules seeded", summary["sodRules"] == 5, summary["sodRules"])

_, violations = call("GET", "/api/sod/violations")
violators = {v["username"] for v in violations}
check("all 10 planted SoD conflicts detected", len(violators) >= 10, f"{len(violators)} users")

_, runs = call("GET", "/api/mining-runs")
last = runs[0]
check("mining run stored", len(runs) >= 1)
check("8 roles proposed", last["roleCount"] == 8, last["roleCount"])
check("coverage >= 0.9", last["coverage"] >= 0.9, round(last["coverage"], 4))
check("ARI >= 0.9", (last["ari"] or 0) >= 0.9, last["ari"])

_, roles = call("GET", f"/api/mining-runs/{last['id']}/roles")
check("no toxic proposed role", all(not r["toxicRules"] for r in roles))

# what-if: give payment.approve to a user who can create payments -> must be blocked
_, perms = call("GET", "/api/permissions")
by_code = {p["code"]: p["id"] for p in perms}
clerk_role = next(r for r in roles if r["name"].startswith("AP Clerk"))
clerk = next(m for m in clerk_role["members"] if m["username"] not in violators)
_, verdict = call("POST", "/api/access-requests/check",
                  {"userId": clerk["userId"], "permissionId": by_code["ERP.payment.approve"]})
check("what-if blocks a toxic grant", verdict["allowed"] is False,
      [c["ruleName"] for c in verdict["conflicts"]])
_, verdict = call("POST", "/api/access-requests/check",
                  {"userId": clerk["userId"], "permissionId": by_code["CRM.contact.read"]})
check("what-if allows a harmless grant", verdict["allowed"] is True)

_, mine = call("GET", f"/api/users/{clerk['userId']}/permissions")
check("user grants are marked role/direct",
      {p["origin"] for p in mine["permissions"]} <= {"role", "direct"}
      and any(p["origin"] == "role" for p in mine["permissions"]))

if failures:
    print(f"\n{len(failures)} check(s) failed")
    sys.exit(1)
print("\nall end-to-end checks passed")
