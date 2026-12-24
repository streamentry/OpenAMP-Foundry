"""PR claim checker — Phase D D3.

Scans files staged for a PR for forbidden claim language in both
markdown prose and Python docstrings/comments. Agents can run this
before creating a PR to catch overclaiming before review.

Extends scripts/safety/check_claims.py (markdown-only) to cover
Python source files as well.

Run it with ``make pr-claim-check`` (scripts/safety/check_pr_claims.py), which
scans only the lines a branch adds.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path


PR_RISKY_PATTERNS: list[tuple[str, str]] = [
    (r"\bproven\b", "Avoid 'proven' — computational scores do not prove biological efficacy"),
    (r"\bsafe in humans\b", "Do not claim human safety without clinical evidence"),
    (r"\bclinically useful\b", "Do not claim clinical utility without clinical evidence"),
    (r"\bAI discovered an antibiotic\b", "Use 'computationally nominated candidate' instead"),
    (r"\bvalidated by computation\b", "Computation triages, does not validate biology"),
    (r"\bdrug candidate\b", "Use 'computationally nominated candidate' until wet-lab confirmation"),
    (r"\bcure\b", "Do not claim curative effects"),
    (r"\bbreakthrough therapy\b", "Do not claim therapeutic breakthroughs"),
    (r"\beffective in humans\b", "No human data exists"),
    (r"\bworld.?first\b", "Avoid 'world-first' unless independently verified"),
    (r"\bproven antimicrobial\b", "Computational prediction is not proof of antimicrobial activity"),
]

# Exemptions are POSIX paths relative to the repository root, not bare file
# names. A bare name exempts every file with that name anywhere in the tree:
# this repo keeps a per-directory AGENTS.md in dozens of folders, so a bare
# "AGENTS.md" would excuse all of them from the scan. Each entry is a file that
# quotes the forbidden phrases on purpose (the policy text, the scanners and
# their tests). tests/checks/test_pr_claim_checker.py requires every entry to
# name a real file, so a dead exemption cannot linger.
PR_ALLOWLIST: frozenset[str] = frozenset({
    "AGENTS.md",
    "MISSION.md",
    "docs/evidence/CLAIM_REVIEW_CHECKLIST.md",
    "scripts/safety/check_claims.py",
    "src/openamp_foundry/checks/pr_claim_checker.py",
    "tests/checks/test_pr_claim_checker.py",
    "tests/test_certificate_claim_discipline.py",
})

SCANNABLE_EXTENSIONS: frozenset[str] = frozenset({".md", ".py", ".rst", ".txt"})


@dataclass
class ClaimViolation:
    file_path: str
    line_number: int
    matched_text: str
    pattern: str
    explanation: str


@dataclass
class PRClaimReport:
    files_scanned: int
    files_with_violations: int
    total_violations: int
    violations: list[ClaimViolation] = field(default_factory=list)
    is_clean: bool = True
    summary: str = ""
    files_skipped: int = 0
    skipped_files: list[str] = field(default_factory=list)


def _relative_to_root(path: Path, root: Path | None = None) -> str | None:
    """Return ``path`` as a POSIX path relative to ``root``, or None if outside.

    ``root`` defaults to the current working directory, which is the repository
    root when the check is run the documented way.
    """
    base = (root if root is not None else Path.cwd()).resolve()
    try:
        return path.resolve().relative_to(base).as_posix()
    except ValueError:
        return None


def _is_allowlisted(
    path: Path, allowlist: frozenset[str], root: Path | None = None
) -> bool:
    """Check if a path, taken relative to ``root``, is in the allowlist.

    A file outside ``root`` is never allowlisted: it is scanned.
    """
    relative = _relative_to_root(path, root)
    return relative is not None and relative in allowlist


def _scan_line(
    file_path: str, line_number: int, line: str, patterns: list[tuple[str, str]]
) -> list[ClaimViolation]:
    """Return one violation per pattern that matches ``line``."""
    return [
        ClaimViolation(
            file_path=file_path,
            line_number=line_number,
            matched_text=line.strip()[:120],
            pattern=pattern,
            explanation=explanation,
        )
        for pattern, explanation in patterns
        if re.search(pattern, line, re.IGNORECASE)
    ]


def _scan_file(path: Path, patterns: list[tuple[str, str]]) -> list[ClaimViolation]:
    """Scan a single file for forbidden claim patterns."""
    violations: list[ClaimViolation] = []
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except Exception:
        return violations
    for i, line in enumerate(text.splitlines(), 1):
        violations.extend(_scan_line(str(path), i, line, patterns))
    return violations


_HUNK_HEADER = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,\d+)? @@")


def parse_added_lines(diff_text: str) -> list[tuple[str, int, str]]:
    """Extract the lines a unified diff adds.

    Returns ``(path, line_number, text)`` for each added line, where ``path`` is
    the new-side path as git prints it (relative to the repository root) and
    ``line_number`` is the line's number in the new file. Removed lines, context
    lines and deleted files are left out. Expects ``git diff`` output with the
    default ``a/`` and ``b/`` prefixes.
    """
    added: list[tuple[str, int, str]] = []
    path: str | None = None
    line_number = 0
    in_hunk = False
    for raw in diff_text.splitlines():
        if raw.startswith("diff --git "):
            path, in_hunk = None, False
            continue
        hunk = _HUNK_HEADER.match(raw)
        if hunk:
            line_number, in_hunk = int(hunk.group(1)), True
            continue
        if not in_hunk:
            if raw.startswith("+++ "):
                target = raw[4:].strip()
                path = target[2:] if target.startswith("b/") else None
            continue
        if raw.startswith("+"):
            if path is not None:
                added.append((path, line_number, raw[1:]))
            line_number += 1
        elif raw.startswith(" "):
            line_number += 1
    return added


def check_added_lines(
    added: list[tuple[str, int, str]],
    patterns: list[tuple[str, str]] | None = None,
    allowlist: frozenset[str] | None = None,
    extensions: frozenset[str] | None = None,
) -> PRClaimReport:
    """Scan only the lines a change adds, as returned by ``parse_added_lines``.

    A whole-file scan of this repository reports every place the policy quotes
    its own forbidden phrases. Scanning added lines asks the narrower question a
    PR author needs answered: did this change introduce such a phrase? The scan
    is lexical, so "not proven" is flagged like "proven"; a person decides.

    ``files_scanned`` counts files with at least one scanned added line.
    """
    if patterns is None:
        patterns = PR_RISKY_PATTERNS
    if allowlist is None:
        allowlist = PR_ALLOWLIST
    if extensions is None:
        extensions = SCANNABLE_EXTENSIONS

    violations: list[ClaimViolation] = []
    scanned: set[str] = set()
    skipped: list[str] = []
    for file_path, line_number, text in added:
        if Path(file_path).suffix not in extensions:
            continue
        if file_path in allowlist:
            if file_path not in skipped:
                skipped.append(file_path)
            continue
        scanned.add(file_path)
        violations.extend(_scan_line(file_path, line_number, text, patterns))

    files_with_violations = len({v.file_path for v in violations})
    if violations:
        summary = (
            f"Found {len(violations)} potential overclaiming violation(s) "
            f"on added lines in {files_with_violations}/{len(scanned)} files. "
            "Review and fix before PR creation."
        )
    else:
        summary = f"No forbidden claim language on added lines in {len(scanned)} scanned files."
    return PRClaimReport(
        files_scanned=len(scanned),
        files_with_violations=files_with_violations,
        total_violations=len(violations),
        violations=violations,
        is_clean=not violations,
        summary=summary,
        files_skipped=len(skipped),
        skipped_files=skipped,
    )


def check_pr_claims(
    files: list[Path],
    patterns: list[tuple[str, str]] | None = None,
    allowlist: frozenset[str] | None = None,
    extensions: frozenset[str] | None = None,
    root: Path | None = None,
) -> PRClaimReport:
    """Scan a list of files for forbidden claim language.

    Args:
        files: List of file paths to scan.
        patterns: Override default PR_RISKY_PATTERNS.
        allowlist: Files to skip, as POSIX paths relative to ``root``.
            Defaults to PR_ALLOWLIST.
        extensions: Only scan these file extensions. Defaults to SCANNABLE_EXTENSIONS.
        root: Directory the allowlist paths are relative to. Defaults to the
            current working directory (the repository root in normal use).

    Returns:
        PRClaimReport with all violations found. Exempted files are listed in
        ``skipped_files`` and are not counted in ``files_scanned``.
    """
    if patterns is None:
        patterns = PR_RISKY_PATTERNS
    if allowlist is None:
        allowlist = PR_ALLOWLIST
    if extensions is None:
        extensions = SCANNABLE_EXTENSIONS

    all_violations: list[ClaimViolation] = []
    files_scanned = 0
    files_with_violations = 0
    skipped: list[str] = []

    for path in files:
        if not path.exists() or not path.is_file():
            continue
        if path.suffix not in extensions:
            continue
        if _is_allowlisted(path, allowlist, root):
            skipped.append(_relative_to_root(path, root) or str(path))
            continue
        files_scanned += 1
        file_violations = _scan_file(path, patterns)
        if file_violations:
            files_with_violations += 1
            all_violations.extend(file_violations)

    is_clean = len(all_violations) == 0

    if is_clean:
        summary = f"No forbidden claim language found in {files_scanned} scanned files."
    else:
        summary = (
            f"Found {len(all_violations)} potential overclaiming violation(s) "
            f"in {files_with_violations}/{files_scanned} files. "
            "Review and fix before PR creation."
        )

    return PRClaimReport(
        files_scanned=files_scanned,
        files_with_violations=files_with_violations,
        total_violations=len(all_violations),
        violations=all_violations,
        is_clean=is_clean,
        summary=summary,
        files_skipped=len(skipped),
        skipped_files=skipped,
    )


def format_pr_claim_report(report: PRClaimReport) -> str:
    """Format a PRClaimReport as a human-readable string."""
    lines = [
        "=== PR CLAIM LANGUAGE CHECK ===",
        f"Files scanned: {report.files_scanned}",
        f"Violations: {report.total_violations}",
        f"Files with violations: {report.files_with_violations}",
    ]
    if report.skipped_files:
        lines.append(f"Files exempted by allowlist: {report.files_skipped}")
        lines.extend(f"  (not scanned) {name}" for name in report.skipped_files)
    lines.append("")
    if report.is_clean:
        lines.append("RESULT: CLEAN — no forbidden claim language found.")
    else:
        lines.append(f"RESULT: {report.total_violations} VIOLATION(S) FOUND")
        lines.append("")
        lines.append("-- VIOLATIONS --")
        for v in report.violations:
            lines.extend([
                f"  File: {v.file_path}:{v.line_number}",
                f"  Text: {v.matched_text}",
                f"  Rule: {v.explanation}",
                "",
            ])
        lines.extend([
            "NOTICE: Fix all violations before creating a PR.",
            "Computational outputs are not biological proof.",
            "Use 'computationally nominated', 'dry-lab candidate', or",
            "'selected for review' instead of proven/validated language.",
        ])
    lines.extend(["", report.summary])
    return "\n".join(lines)
