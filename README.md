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
