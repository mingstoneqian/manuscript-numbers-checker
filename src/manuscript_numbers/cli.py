"""Command-line interface: manuscript-numbers-checker audit MANUSCRIPT [options]."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import __version__
from .core import audit


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        prog="manuscript-numbers-checker",
        description="Audit numbers in a manuscript (Markdown, text or DOCX) against source "
                    "CSV/JSON values: percentages, CIs, totals, stale values and "
                    "abstract/body/table consistency.")
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)
    a = sub.add_parser("audit", help="run all checks on a manuscript")
    a.add_argument("manuscript", help="manuscript .md, .txt or .docx")
    a.add_argument("--source", help="source values .csv (key,value / key,parts,total) or .json")
    a.add_argument("--stale", help="text file of stale values/phrases, one per line")
    a.add_argument("--abs-tol", type=float, default=0.0, help="absolute rounding tolerance")
    a.add_argument("--rel-tol", type=float, default=0.0, help="relative rounding tolerance")
    a.add_argument("--pct-tol", type=float, default=0.05,
                   help="percentage-point tolerance (default 0.05)")
    a.add_argument("--log-scale", action="store_true",
                   help="treat CIs as ratio measures (log scale)")
    a.add_argument("--no-consistency", action="store_true",
                   help="skip abstract/body/table consistency check")
    a.add_argument("--format", choices=["md", "json"], default="md")
    a.add_argument("--output", help="write report to this file instead of stdout")
    a.add_argument("--no-fail", action="store_true",
                   help="exit 0 even when checks are flagged (default: exit 1)")
    args = parser.parse_args(argv)

    report = audit(args.manuscript, source_path=args.source, stale_path=args.stale,
                   abs_tol=args.abs_tol, rel_tol=args.rel_tol, pct_tol=args.pct_tol,
                   log_scale=args.log_scale, consistency=not args.no_consistency)
    out = (json.dumps(report.to_dict(), indent=2) if args.format == "json"
           else report.to_markdown())
    if args.output:
        Path(args.output).write_text(out + "\n", encoding="utf-8")
        print(f"{report.passed} PASS, {report.flagged} CHECK -> {args.output}")
    else:
        print(out)
    return 0 if (args.no_fail or report.flagged == 0) else 1


if __name__ == "__main__":
    sys.exit(main())
