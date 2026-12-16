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
