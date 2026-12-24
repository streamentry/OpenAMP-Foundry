"""Scan the lines a change adds for overclaiming language.

Compares the working tree with the merge base of HEAD and a base ref, so it
covers committed and uncommitted edits to tracked files. Files that git does
not track yet are not seen: stage them with ``git add -N`` first.

Usage:
    python scripts/safety/check_pr_claims.py
    python scripts/safety/check_pr_claims.py --base origin/main --fail-on-findings
    make pr-claim-check

Exit codes: 0 clean (or findings, without --fail-on-findings), 3 findings with
--fail-on-findings, 2 the scan could not run. A scan that could not run is
never reported as clean.
"""

from __future__ import annotations

import argparse
import subprocess
import sys

from openamp_foundry.checks.pr_claim_checker import (
    check_added_lines,
    format_pr_claim_report,
    parse_added_lines,
)

EXIT_FINDINGS = 3
EXIT_NOT_RUN = 2


def _git(*args: str) -> str:
    done = subprocess.run(
        ["git", "-c", "core.quotepath=off", *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    if done.returncode != 0:
        raise RuntimeError(done.stderr.strip() or f"git {args[0]} failed")
    return done.stdout


def added_lines_against(base: str) -> list[tuple[str, int, str]]:
    """Return the lines added since the merge base of HEAD and ``base``."""
    merge_base = _git("merge-base", "HEAD", base).strip()
    diff = _git("diff", "--unified=0", "--no-color", "--no-ext-diff", merge_base, "--")
    return parse_added_lines(diff)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--base", default="origin/main", help="Ref the change will merge into")
    parser.add_argument(
        "--fail-on-findings", action="store_true", help=f"Exit {EXIT_FINDINGS} if findings exist"
    )
    args = parser.parse_args(argv)

    try:
        added = added_lines_against(args.base)
    except (RuntimeError, OSError) as error:
        print(f"NOT RUN: could not diff against {args.base}: {error}", file=sys.stderr)
        return EXIT_NOT_RUN

    report = check_added_lines(added)
    print(f"Base: {args.base}; added lines read: {len(added)}")
    print(format_pr_claim_report(report))
    if args.fail_on_findings and not report.is_clean:
        return EXIT_FINDINGS
    return 0


if __name__ == "__main__":
    sys.exit(main())
