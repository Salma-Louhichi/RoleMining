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

    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
