"""Command line: `python -m roleminer.cli generate|mine|import-keycloak`."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import pandas as pd

from roleminer.generator import DatasetGenerator, GeneratorConfig
from roleminer.matrix import build_matrix, load_grants_csv
from roleminer.mining import MiningResult, RoleMiner, confusion_table, toxic_roles


def _print(obj: object) -> None:
    print(json.dumps(obj, indent=2, default=str))


def cmd_generate(args: argparse.Namespace) -> int:
    cfg = GeneratorConfig(users=args.users, seed=args.seed, extra_rate=args.extra_rate,
                          missing_rate=args.missing_rate, second_role_rate=args.second_role_rate,
                          sod_conflicts=args.sod_conflicts)
    ds = DatasetGenerator(cfg).generate()
    out: dict = {"stats": ds.stats, "planted_sod_users": ds.planted_sod_users}
    if args.csv_dir:
        csv_dir = Path(args.csv_dir)
        csv_dir.mkdir(parents=True, exist_ok=True)
        ds.grants.merge(ds.users, on="username").to_csv(csv_dir / "grants.csv", index=False)
        ds.sod_rules.to_csv(csv_dir / "sod_rules.csv", index=False)
        out["csv_dir"] = str(csv_dir)
    if not args.no_db:
        from roleminer.db import get_engine, write_dataset
        out["database"] = write_dataset(get_engine(), ds)
    _print(out)
    return 0


def _write_report(result: MiningResult, grants: pd.DataFrame, sod_rules: pd.DataFrame | None,
                  report_dir: Path) -> None:
    report_dir.mkdir(parents=True, exist_ok=True)
    prefix = result.algorithm
    (report_dir / f"{prefix}-summary.json").write_text(json.dumps({
        **result.summary(),
        "silhouette_curve": result.silhouette_curve,
        "roles": [{"name": r.name, "members": len(r.members), "permissions": r.permissions}
                  for r in result.roles],
        "toxic_roles": toxic_roles(result.roles, sod_rules) if sod_rules is not None else {},
    }, indent=2))
    if "true_role" in grants and grants["true_role"].notna().all():
        truth = grants.drop_duplicates("username").set_index("username")["true_role"]
        confusion_table(result, truth).to_csv(report_dir / f"{prefix}-confusion.csv")
    if result.silhouette_curve:
        try:
            import matplotlib
            matplotlib.use("Agg")
            import matplotlib.pyplot as plt
        except ImportError:  # optional extra: pip install -e ".[report]"
            return
        ks = sorted(result.silhouette_curve)
        fig, ax = plt.subplots(figsize=(6, 3.2), dpi=150)
        ax.plot(ks, [result.silhouette_curve[k] for k in ks], marker="o", color="#2a6f97")
        best = result.params["k"]
        ax.axvline(best, color="#999", linestyle="--", linewidth=1)
        ax.annotate(f"k = {best}", (best, result.silhouette_curve[best]),
                    textcoords="offset points", xytext=(8, 2), fontsize=9)
        ax.set_xlabel("number of roles (k)")
        ax.set_ylabel("silhouette score")
        ax.set_xticks(ks)
        ax.spines[["top", "right"]].set_visible(False)
        ax.grid(axis="y", alpha=0.3)
        fig.tight_layout()
        fig.savefig(report_dir / "silhouette-vs-k.png")
        plt.close(fig)


def cmd_mine(args: argparse.Namespace) -> int:
    engine = None
    sod_rules = None
    if args.csv:
        grants = load_grants_csv(args.csv)
    else:
        from roleminer.db import get_engine, load_grants, load_sod_rules
        engine = get_engine()
        grants = load_grants(engine, None if args.source == "all" else args.source)
        sod_rules = load_sod_rules(engine)
    if grants.empty:
        print("no grants found: run `generate` or an import first", file=sys.stderr)
        return 1
    matrix = build_matrix(grants)
    per_user = grants.drop_duplicates("username").set_index("username")
    job_titles = per_user.get("job_title")
    true_roles = per_user.get("true_role")

    miner = RoleMiner(threshold=args.threshold)
    if args.algorithm == "dbscan":
        result = miner.mine_dbscan(matrix, eps=args.eps, min_samples=args.min_samples,
                                   job_titles=job_titles, true_roles=true_roles)
    else:
        result = miner.mine_agglomerative(matrix, k_min=args.k_min, k_max=args.k_max, k=args.k,
                                          job_titles=job_titles, true_roles=true_roles)
    out = result.summary()
    if result.silhouette_curve:
        out["silhouette_curve"] = {k: round(v, 4) for k, v in result.silhouette_curve.items()}
    out["roles"] = [f"{r.name}: {len(r.members)} members, {len(r.permissions)} permissions"
                    for r in result.roles]
    if sod_rules is not None:
        out["toxic_roles"] = toxic_roles(result.roles, sod_rules)
    if engine is not None and not args.no_db:
        from roleminer.db import write_mining_result
        out["run_id"] = write_mining_result(engine, result)
    if args.report_dir:
        _write_report(result, grants, sod_rules, Path(args.report_dir))
    _print(out)
    return 0


def cmd_import_keycloak(args: argparse.Namespace) -> int:
    from roleminer.keycloak_import import load_export, parse_realm
    users, grants, perms = parse_realm(load_export(args.path))
    out: dict = {"users": len(users), "grants": len(grants), "permissions": len(perms)}
    if not args.no_db:
        from roleminer.db import get_engine, replace_source
        out["database"] = replace_source(get_engine(), users, grants, perms, "keycloak")
    _print(out)
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="roleminer", description=__doc__)
    sub = p.add_subparsers(dest="command", required=True)

    g = sub.add_parser("generate", help="generate a synthetic company and load it")
    g.add_argument("--users", type=int, default=500)
    g.add_argument("--seed", type=int, default=42)
    g.add_argument("--extra-rate", type=float, default=0.05)
    g.add_argument("--missing-rate", type=float, default=0.03)
    g.add_argument("--second-role-rate", type=float, default=0.04)
    g.add_argument("--sod-conflicts", type=int, default=10)
    g.add_argument("--csv-dir", help="also write grants.csv and sod_rules.csv here")
    g.add_argument("--no-db", action="store_true", help="do not touch the database")
    g.set_defaults(func=cmd_generate)

    m = sub.add_parser("mine", help="mine candidate roles and store the run")
    m.add_argument("--algorithm", choices=["agglomerative", "dbscan"], default="agglomerative")
    m.add_argument("--k-min", type=int, default=4)
    m.add_argument("--k-max", type=int, default=15)
    m.add_argument("--k", type=int, help="fixed number of roles (skips the silhouette sweep)")
    m.add_argument("--eps", type=float, default=0.25, help="DBSCAN neighbourhood radius")
    m.add_argument("--min-samples", type=int, default=5)
    m.add_argument("--threshold", type=float, default=0.8,
                   help="share of members that must hold a permission for it to join the role")
    m.add_argument("--source", default="synthetic", help="synthetic | keycloak | all")
    m.add_argument("--csv", help="mine a grants CSV instead of the database")
    m.add_argument("--report-dir", help="write summary JSON, confusion CSV and silhouette chart")
    m.add_argument("--no-db", action="store_true", help="do not store the run")
    m.set_defaults(func=cmd_mine)

    k = sub.add_parser("import-keycloak", help="load users and roles from a realm export")
    k.add_argument("path", help="realm export JSON file, or the export directory")
    k.add_argument("--no-db", action="store_true")
    k.set_defaults(func=cmd_import_keycloak)
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
