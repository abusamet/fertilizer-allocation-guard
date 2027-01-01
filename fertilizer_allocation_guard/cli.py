# SPDX-License-Identifier: MIT
"""Command line entry point."""
from __future__ import annotations

import argparse
import sys
from datetime import date
from pathlib import Path
from typing import List, Optional

from .core import (
    audit,
    read_allocations,
    read_sales,
    read_waitlist,
    render_csv,
    render_json,
    render_text,
)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="fertilizer-allocation-guard",
        description=(
            "Offline audit of fertilizer dealer allocation, stock, "
            "sale prices and farmer waitlists from CSV files."
        ),
    )
    sub = parser.add_subparsers(dest="command", required=True)
    run = sub.add_parser("audit", help="run an audit")
    run.add_argument("--allocations", required=True, help="allocations CSV")
    run.add_argument("--sales", required=True, help="sales CSV")
    run.add_argument("--waitlist", help="optional farmer waitlist CSV")
    run.add_argument(
        "--max-kg-per-bigha",
        type=float,
        default=0.0,
        help="flag sales above this kg per bigha (0 = off)",
    )
    run.add_argument(
        "--max-kg-per-farmer",
        type=float,
        default=0.0,
        help="cap total kg per phone per fertilizer (0 = off)",
    )
    run.add_argument(
        "--held-stock-days",
        type=int,
        default=3,
        help="flag stock held while a farmer waits at least this many days",
    )
    run.add_argument("--today", help="override today (YYYY-MM-DD)")
    run.add_argument("--format", choices=["text", "json", "csv"], default="text")
    run.add_argument("--lang", choices=["en", "bn"], default="en")
    run.add_argument(
        "--strict",
        action="store_true",
        help="exit 2 when any critical flag is found",
    )
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    allocations = read_allocations(Path(args.allocations))
    sales = read_sales(Path(args.sales))
    waitlist = read_waitlist(Path(args.waitlist)) if args.waitlist else []
    today = date.fromisoformat(args.today) if args.today else None
    report = audit(
        allocations,
        sales,
        waitlist,
        max_kg_per_bigha=args.max_kg_per_bigha,
        max_kg_per_farmer=args.max_kg_per_farmer,
        held_stock_days=args.held_stock_days,
        today=today,
    )
    if args.format == "json":
        sys.stdout.write(render_json(report))
    elif args.format == "csv":
        sys.stdout.write(render_csv(report))
    else:
        sys.stdout.write(render_text(report, lang=args.lang))
    if args.strict and report.critical_count:
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
