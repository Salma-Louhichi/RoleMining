# RoleMiner

[![ci](https://github.com/Salma-Louhichi/RoleMining/actions/workflows/ci.yml/badge.svg)](https://github.com/Salma-Louhichi/RoleMining/actions/workflows/ci.yml)

Role mining and Segregation of Duties (SoD) checks for access governance.

Companies accumulate thousands of individual access grants. RoleMiner reads "who has which
permission" and:

- **proposes roles** by clustering users with similar access (Python, scikit-learn);
- **detects SoD violations**, i.e. users holding two permissions that should never be combined,
  such as creating and approving a payment;
- **checks access requests before they are granted**: would this permission create a violation?

Results are served by a C#/.NET 10 REST API backed by SQL Server.

## Results

Synthetic company: 500 users, 40 permissions, 4,069 grants, seed 42. The generator plants 8 known
business roles, then adds noise (5% extra grants, 3% missing grants, a few users with two roles) and
10 users with an SoD conflict. Because the true roles are known, the mining can be scored.

| | Agglomerative, average linkage | DBSCAN (eps 0.25) |
|---|---|---|
| Roles proposed (8 planted) | **8** | 8 |
| Adjusted Rand index against the true roles | **0.965** | 0.955 |
| Coverage (grants explained by roles) | **93.0%** | 90.1% |
| Direct grants left to review | **286** | 402 |
| Silhouette | 0.761 | 0.794 (without outliers) |
| Outliers | none | 15 users |

- Without noise, the true roles are recovered exactly (ARI = 1.0).
- All 10 planted SoD conflicts are detected, and no proposed role contains a forbidden combination.
- DBSCAN flags users who fit no role, but depends heavily on `eps`: at 0.30 it merges two roles and
  ARI falls to 0.85.

The number of roles is chosen by the best silhouette score:

![Silhouette score by number of roles, peaking at 8](docs/results/silhouette-vs-k.png)

[True roles against proposed roles](docs/results/agglomerative-jaccard-confusion.csv), as counts of users.

## Architecture

```mermaid
flowchart LR
  subgraph Python["miner/ (Python)"]
    G[generator.py<br/>synthetic users and grants]
    K[keycloak_import.py<br/>realm export JSON]
    M[mining.py<br/>Pandas + scikit-learn]
  end
  DB[(SQL Server 2022)]
  subgraph Dotnet["api/ (C# / .NET 10)"]
    A[ASP.NET Core API<br/>EF Core]
    S[SodService]
  end
  C[Swagger UI / curl]
  G --> DB
  K --> DB
  DB --> M
  M -- candidate roles + metrics --> DB
  DB <--> A
  A --> S
  C -- REST/JSON --> A
```

Python does the data science; C# owns the SoD rules and the API. They share only the database. EF Core
migrations own the schema ([readable copy](db/schema.sql)), and Python only reads and writes rows.

## Run it

You need Docker. On Apple Silicon, enable Rosetta emulation in Docker Desktop (the SQL Server image is
x86 only).

```bash
cp .env.example .env        # then set your own password
docker compose up -d --build
docker compose run --rm miner generate --users 500 --seed 42
docker compose run --rm miner mine --k-min 4 --k-max 15 --threshold 0.8
```

Open <http://localhost:8080/swagger>. If port 8080 is taken, change `API_PORT` in `.env`.

`generate` **replaces everything** in the database. Other commands:

```bash
docker compose run --rm miner mine --algorithm dbscan --eps 0.25
docker compose run --rm -v "$PWD/realm.json:/tmp/realm.json" miner import-keycloak /tmp/realm.json
```

The miner also works from CSV, without a database: `generate --no-db --csv-dir out`, then
`mine --csv out/grants.csv`.

## API

| Method | Route | |
|---|---|---|
| GET | `/api/users?department=&page=&pageSize=` | Users, paginated |
| GET | `/api/users/{id}/permissions` | Grants, each marked `role` or `direct` |
| GET | `/api/permissions` | Permission catalogue with risk level |
| GET | `/api/mining-runs` | Run history with metrics |
| GET | `/api/mining-runs/{id}/roles` | Proposed roles, members, and any SoD rule they break |
| GET, POST | `/api/sod/rules` | List or add rules |
| GET, DELETE | `/api/sod/rules/{id}` | Read or remove a rule |
| GET | `/api/sod/violations?severity=` | Users currently breaking a rule |
| POST | `/api/access-requests/check` | Would this grant create a violation? |
| GET | `/api/reports/summary` | KPIs |
| GET | `/health` | Health, including the database |

Asking for `ERP.payment.approve` for an AP clerk, who already creates vendors and payments (ids vary):

```bash
curl -X POST localhost:8080/api/access-requests/check \
  -H 'Content-Type: application/json' -d '{"userId": 509, "permissionId": 50}'
```
```json
{
  "userId": 509,
  "permissionId": 50,
  "permissionCode": "ERP.payment.approve",
  "alreadyHeld": false,
  "allowed": false,
  "conflicts": [
    {
      "ruleId": 6,
      "ruleName": "Create vendor vs approve payment",
      "severity": "high",
      "conflictingPermissionId": 45,
      "conflictingPermissionCode": "ERP.vendor.create"
    },
    {
      "ruleId": 7,
      "ruleName": "Create payment vs approve payment",
      "severity": "high",
      "conflictingPermissionId": 49,
      "conflictingPermissionCode": "ERP.payment.create"
    }
  ]
}
```

## How the mining works

1. Build a binary user × permission matrix.
2. Measure Jaccard distance between users. It compares the permissions people share and ignores the ones
   neither has, which matters because most users lack most permissions.
3. Cluster for k = 4 to 15 and keep the k with the best silhouette.
4. A permission joins the role if at least 80% of the cluster holds it. Anything else is a **direct
   grant**, which is what an access review should look at.
5. The API checks each proposed role against the SoD rules, so a common violation cannot quietly become
   an official role.

These are *candidate* roles: a person still has to approve them.

## Tests

| Layer | What |
|---|---|
| Python (pytest, 36) | Generator, matrix, mining, Keycloak parsing, CLI |
| C# unit (xUnit, 24) | SoD logic and rule validation, no database |
| C# integration (24) | The API against a real SQL Server started by Testcontainers |
| End to end | `./scripts/e2e.sh`: full stack up, data generated and mined, API answers checked |

```bash
cd miner && python3.12 -m venv .venv && .venv/bin/pip install -e ".[dev]" && .venv/bin/pytest
cd api && dotnet test       # needs the .NET 10 SDK and Docker
./scripts/e2e.sh            # replaces the data in the local database
```

GitHub Actions runs all of this, with test reports and a coverage summary.

## Limits

- The data is synthetic, and its noise is simpler than real access data. Expect lower scores on a real
  company.
- Each user gets one mined role. A second role shows up as direct grants.
- The Keycloak import reads direct realm and client roles, not roles inherited through groups. It has been
  tested on a small sample export, which is too small to mine meaningfully.
- The API has no authentication and connects as `sa`. It is a local demo, not ready for production.

## Next steps

Keycloak-protected API with admin and auditor roles, an audit log for rule changes, and deployment to
Azure after CI.

Built with Claude Code.
