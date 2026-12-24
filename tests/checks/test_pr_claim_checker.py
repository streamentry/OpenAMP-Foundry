"""Tests for pr_claim_checker module (D3)."""
from __future__ import annotations

import pytest
from pathlib import Path

from openamp_foundry.checks.pr_claim_checker import (
    ClaimViolation,
    PRClaimReport,
    PR_ALLOWLIST,
    PR_RISKY_PATTERNS,
    SCANNABLE_EXTENSIONS,
    _is_allowlisted,
    _scan_file,
    check_added_lines,
    check_pr_claims,
    format_pr_claim_report,
    parse_added_lines,
)


# --- ClaimViolation ---

class TestClaimViolation:
    def test_is_dataclass(self):
        v = ClaimViolation(
            file_path="docs/foo.md",
            line_number=3,
            matched_text="This is proven",
            pattern=r"\bproven\b",
            explanation="Avoid proven",
        )
        assert isinstance(v, ClaimViolation)

    def test_fields_accessible(self):
        v = ClaimViolation("f.py", 1, "text", r"\bproven\b", "msg")
        assert v.file_path == "f.py"
        assert v.line_number == 1
        assert v.matched_text == "text"
        assert v.pattern == r"\bproven\b"
        assert v.explanation == "msg"

    def test_line_number_stored(self):
        v = ClaimViolation("x.md", 42, "line", "p", "e")
        assert v.line_number == 42

    def test_matched_text_stored(self):
        v = ClaimViolation("x.md", 1, "matched content", "p", "e")
        assert v.matched_text == "matched content"

    def test_explanation_stored(self):
        v = ClaimViolation("x.md", 1, "t", "p", "do not use proven")
        assert "proven" in v.explanation


# --- PRClaimReport ---

class TestPRClaimReport:
    def test_is_dataclass(self):
        r = PRClaimReport(files_scanned=0, files_with_violations=0, total_violations=0)
        assert isinstance(r, PRClaimReport)

    def test_default_is_clean(self):
        r = PRClaimReport(files_scanned=5, files_with_violations=0, total_violations=0)
        assert r.is_clean is True

    def test_default_violations_empty(self):
        r = PRClaimReport(files_scanned=0, files_with_violations=0, total_violations=0)
        assert r.violations == []

    def test_fields_accessible(self):
        r = PRClaimReport(files_scanned=3, files_with_violations=1, total_violations=2)
        assert r.files_scanned == 3
        assert r.files_with_violations == 1
        assert r.total_violations == 2

    def test_summary_stored(self):
        r = PRClaimReport(0, 0, 0, summary="all good")
        assert r.summary == "all good"


# --- _is_allowlisted ---

class TestIsAllowlisted:
    def test_allowlisted_by_root_relative_path(self, tmp_path):
        f = tmp_path / "AGENTS.md"
        f.write_text("content")
        assert _is_allowlisted(f, PR_ALLOWLIST, root=tmp_path) is True

    def test_not_allowlisted(self, tmp_path):
        f = tmp_path / "new_doc.md"
        f.write_text("content")
        assert _is_allowlisted(f, PR_ALLOWLIST, root=tmp_path) is False

    def test_same_name_in_other_directory_not_allowlisted(self, tmp_path):
        """A bare name must not exempt every file that shares it.

        The repo keeps a per-directory AGENTS.md in dozens of folders. Only
        the root contract quotes the forbidden phrases on purpose.
        """
        nested = tmp_path / "docs" / "research" / "AGENTS.md"
        nested.parent.mkdir(parents=True)
        nested.write_text("content")
        assert _is_allowlisted(nested, PR_ALLOWLIST, root=tmp_path) is False

    def test_scanner_source_allowlisted_only_at_its_real_path(self, tmp_path):
        real = tmp_path / "scripts" / "safety" / "check_claims.py"
        real.parent.mkdir(parents=True)
        real.write_text("content")
        stray = tmp_path / "check_claims.py"
        stray.write_text("content")
        assert _is_allowlisted(real, PR_ALLOWLIST, root=tmp_path) is True
        assert _is_allowlisted(stray, PR_ALLOWLIST, root=tmp_path) is False

    def test_file_outside_root_never_allowlisted(self, tmp_path):
        root = tmp_path / "repo"
        root.mkdir()
        outside = tmp_path / "AGENTS.md"
        outside.write_text("content")
        assert _is_allowlisted(outside, PR_ALLOWLIST, root=root) is False

    def test_relative_path_resolved_against_working_directory(self, tmp_path, monkeypatch):
        (tmp_path / "MISSION.md").write_text("content")
        monkeypatch.chdir(tmp_path)
        assert _is_allowlisted(Path("MISSION.md"), PR_ALLOWLIST) is True
        assert _is_allowlisted(Path("./MISSION.md"), PR_ALLOWLIST) is True

    def test_custom_allowlist(self, tmp_path):
        f = tmp_path / "custom.md"
        f.write_text("content")
        custom = frozenset({"custom.md"})
        assert _is_allowlisted(f, custom, root=tmp_path) is True

    def test_empty_allowlist_never_matches(self, tmp_path):
        f = tmp_path / "AGENTS.md"
        f.write_text("content")
        assert _is_allowlisted(f, frozenset(), root=tmp_path) is False

    def test_every_default_entry_names_a_real_repo_file(self):
        """A dead exemption hides nothing today and misleads tomorrow."""
        repo_root = Path(__file__).resolve().parents[2]
        missing = sorted(e for e in PR_ALLOWLIST if not (repo_root / e).is_file())
        assert missing == []


# --- _scan_file ---

class TestScanFile:
    def test_no_violations_clean_file(self, tmp_path):
        f = tmp_path / "clean.md"
        f.write_text("This is a computationally nominated candidate.")
        result = _scan_file(f, PR_RISKY_PATTERNS)
        assert result == []

    def test_detects_proven(self, tmp_path):
        f = tmp_path / "bad.md"
        f.write_text("This peptide is proven to work.")
        result = _scan_file(f, PR_RISKY_PATTERNS)
        assert len(result) >= 1
        assert any(r"\bproven\b" == v.pattern for v in result)

    def test_detects_drug_candidate(self, tmp_path):
        f = tmp_path / "bad.md"
        f.write_text("This is a drug candidate for treatment.")
        result = _scan_file(f, PR_RISKY_PATTERNS)
        assert any("drug candidate" in v.pattern for v in result)

    def test_detects_cure(self, tmp_path):
        f = tmp_path / "bad.md"
        f.write_text("This peptide can cure infections.")
        result = _scan_file(f, PR_RISKY_PATTERNS)
        assert any(r"\bcure\b" == v.pattern for v in result)

    def test_detects_effective_in_humans(self, tmp_path):
        f = tmp_path / "bad.md"
        f.write_text("It is effective in humans.")
        result = _scan_file(f, PR_RISKY_PATTERNS)
        assert len(result) >= 1

    def test_line_number_correct(self, tmp_path):
        f = tmp_path / "bad.md"
        f.write_text("line one\nline two\nThis is proven.\n")
        result = _scan_file(f, PR_RISKY_PATTERNS)
        proven = [v for v in result if r"\bproven\b" == v.pattern]
        assert proven[0].line_number == 3

    def test_matched_text_truncated(self, tmp_path):
        f = tmp_path / "bad.md"
        long_line = "This is proven " + "x" * 200
        f.write_text(long_line)
        result = _scan_file(f, PR_RISKY_PATTERNS)
        assert len(result[0].matched_text) <= 120

    def test_case_insensitive(self, tmp_path):
        f = tmp_path / "bad.md"
        f.write_text("PROVEN effective.")
        result = _scan_file(f, PR_RISKY_PATTERNS)
        assert len(result) >= 1

    def test_python_file_scanned(self, tmp_path):
        f = tmp_path / "module.py"
        f.write_text('"""This is proven to work."""\n')
        result = _scan_file(f, PR_RISKY_PATTERNS)
        assert len(result) >= 1

    def test_nonexistent_file_returns_empty(self, tmp_path):
        f = tmp_path / "does_not_exist.md"
        result = _scan_file(f, PR_RISKY_PATTERNS)
        assert result == []

    def test_multiple_violations_same_file(self, tmp_path):
        f = tmp_path / "bad.md"
        f.write_text("This is proven.\nAlso effective in humans.\n")
        result = _scan_file(f, PR_RISKY_PATTERNS)
        assert len(result) >= 2

    def test_file_path_stored(self, tmp_path):
        f = tmp_path / "bad.md"
        f.write_text("proven")
        result = _scan_file(f, PR_RISKY_PATTERNS)
        assert str(f) in result[0].file_path


# --- check_pr_claims ---

class TestCheckPRClaims:
    def test_empty_files_list(self):
        report = check_pr_claims([])
        assert report.files_scanned == 0
        assert report.is_clean is True

    def test_clean_file_no_violations(self, tmp_path):
        f = tmp_path / "clean.md"
        f.write_text("This is a computationally nominated dry-lab candidate.")
        report = check_pr_claims([f])
        assert report.is_clean is True
        assert report.total_violations == 0

    def test_file_with_violation_detected(self, tmp_path):
        f = tmp_path / "bad.md"
        f.write_text("This peptide is proven to work.")
        report = check_pr_claims([f])
        assert report.is_clean is False
        assert report.total_violations >= 1

    def test_returns_prclaim_report(self, tmp_path):
        f = tmp_path / "x.md"
        f.write_text("clean")
        report = check_pr_claims([f])
        assert isinstance(report, PRClaimReport)

    def test_files_scanned_count(self, tmp_path):
        f1 = tmp_path / "a.md"
        f2 = tmp_path / "b.md"
        f1.write_text("clean")
        f2.write_text("also clean")
        report = check_pr_claims([f1, f2])
        assert report.files_scanned == 2

    def test_allowlisted_file_not_scanned(self, tmp_path):
        f = tmp_path / "AGENTS.md"
        f.write_text("proven drug candidate cures")
        report = check_pr_claims([f], root=tmp_path)
        assert report.files_scanned == 0
        assert report.is_clean is True

    def test_unscannable_extension_skipped(self, tmp_path):
        f = tmp_path / "data.csv"
        f.write_text("proven")
        report = check_pr_claims([f])
        assert report.files_scanned == 0

    def test_nonexistent_file_skipped(self, tmp_path):
        f = tmp_path / "missing.md"
        report = check_pr_claims([f])
        assert report.files_scanned == 0

    def test_files_with_violations_count(self, tmp_path):
        f1 = tmp_path / "bad.md"
        f2 = tmp_path / "ok.md"
        f1.write_text("proven")
        f2.write_text("computationally nominated")
        report = check_pr_claims([f1, f2])
        assert report.files_with_violations == 1

    def test_violations_list_populated(self, tmp_path):
        f = tmp_path / "bad.md"
        f.write_text("this is proven to work")
        report = check_pr_claims([f])
        assert len(report.violations) >= 1
        assert isinstance(report.violations[0], ClaimViolation)

    def test_custom_patterns_used(self, tmp_path):
        f = tmp_path / "test.md"
        f.write_text("CUSTOM_FORBIDDEN appears here")
        custom = [("CUSTOM_FORBIDDEN", "do not use this")]
        report = check_pr_claims([f], patterns=custom)
        assert report.total_violations >= 1

    def test_custom_allowlist_applied(self, tmp_path):
        f = tmp_path / "skip_me.md"
        f.write_text("proven")
        report = check_pr_claims(
            [f], allowlist=frozenset({"skip_me.md"}), root=tmp_path
        )
        assert report.files_scanned == 0
        assert report.files_skipped == 1
        assert report.skipped_files == ["skip_me.md"]

    def test_nested_namesake_of_allowlisted_file_is_scanned(self, tmp_path):
        top = tmp_path / "AGENTS.md"
        top.write_text("proven")
        nested = tmp_path / "docs" / "AGENTS.md"
        nested.parent.mkdir()
        nested.write_text("proven drug candidate")
        report = check_pr_claims([top, nested], root=tmp_path)
        assert report.skipped_files == ["AGENTS.md"]
        assert report.files_scanned == 1
        assert report.is_clean is False
        assert {v.file_path for v in report.violations} == {str(nested)}

    def test_exempted_files_are_named_in_the_formatted_report(self, tmp_path):
        top = tmp_path / "AGENTS.md"
        top.write_text("proven")
        text = format_pr_claim_report(check_pr_claims([top], root=tmp_path))
        assert "Files exempted by allowlist: 1" in text
        assert "(not scanned) AGENTS.md" in text

    def test_custom_extensions_applied(self, tmp_path):
        f = tmp_path / "data.xyz"
        f.write_text("proven")
        report = check_pr_claims([f], extensions=frozenset({".xyz"}))
        assert report.files_scanned == 1

    def test_summary_nonempty(self, tmp_path):
        f = tmp_path / "x.md"
        f.write_text("clean")
        report = check_pr_claims([f])
        assert len(report.summary) > 0

    def test_clean_summary_no_violations(self, tmp_path):
        f = tmp_path / "x.md"
        f.write_text("clean")
        report = check_pr_claims([f])
        assert "No forbidden" in report.summary or "no forbidden" in report.summary.lower()

    def test_violation_summary_mentions_count(self, tmp_path):
        f = tmp_path / "bad.md"
        f.write_text("this is proven")
        report = check_pr_claims([f])
        assert "1" in report.summary

    def test_python_file_extension_scanned(self, tmp_path):
        f = tmp_path / "module.py"
        f.write_text('"""proven"""')
        report = check_pr_claims([f])
        assert report.files_scanned == 1

    def test_rst_file_scanned(self, tmp_path):
        f = tmp_path / "doc.rst"
        f.write_text("proven")
        report = check_pr_claims([f])
        assert report.files_scanned == 1

    def test_multiple_violations_in_one_file(self, tmp_path):
        f = tmp_path / "bad.md"
        f.write_text("proven\neffective in humans\ncure all infections")
        report = check_pr_claims([f])
        assert report.total_violations >= 2

    def test_is_clean_true_for_no_violations(self, tmp_path):
        f = tmp_path / "x.md"
        f.write_text("dry-lab candidate selected for review")
        report = check_pr_claims([f])
        assert report.is_clean is True

    def test_is_clean_false_for_violations(self, tmp_path):
        f = tmp_path / "x.md"
        f.write_text("proven drug candidate")
        report = check_pr_claims([f])
        assert report.is_clean is False

    def test_violation_file_path_matches(self, tmp_path):
        f = tmp_path / "bad.md"
        f.write_text("proven")
        report = check_pr_claims([f])
        assert str(f) in report.violations[0].file_path

    def test_violation_line_number_positive(self, tmp_path):
        f = tmp_path / "bad.md"
        f.write_text("proven")
        report = check_pr_claims([f])
        assert report.violations[0].line_number >= 1

    def test_pr_risky_patterns_not_empty(self):
        assert len(PR_RISKY_PATTERNS) > 0

    def test_pr_allowlist_not_empty(self):
        assert len(PR_ALLOWLIST) > 0

    def test_scannable_extensions_contains_md(self):
        assert ".md" in SCANNABLE_EXTENSIONS


# --- format_pr_claim_report ---

class TestFormatPRClaimReport:
    def _clean_report(self, tmp_path) -> PRClaimReport:
        f = tmp_path / "clean.md"
        f.write_text("computationally nominated")
        return check_pr_claims([f])

    def _violation_report(self, tmp_path) -> PRClaimReport:
        f = tmp_path / "bad.md"
        f.write_text("this is proven to work")
        return check_pr_claims([f])

    def test_returns_string(self, tmp_path):
        r = self._clean_report(tmp_path)
        assert isinstance(format_pr_claim_report(r), str)

    def test_contains_header(self, tmp_path):
        r = self._clean_report(tmp_path)
        assert "PR CLAIM LANGUAGE CHECK" in format_pr_claim_report(r)

    def test_clean_result_shown(self, tmp_path):
        r = self._clean_report(tmp_path)
        text = format_pr_claim_report(r)
        assert "CLEAN" in text

    def test_violation_result_shown(self, tmp_path):
        r = self._violation_report(tmp_path)
        text = format_pr_claim_report(r)
        assert "VIOLATION" in text

    def test_notice_in_violation_report(self, tmp_path):
        r = self._violation_report(tmp_path)
        text = format_pr_claim_report(r)
        assert "NOTICE" in text

    def test_files_scanned_shown(self, tmp_path):
        r = self._clean_report(tmp_path)
        text = format_pr_claim_report(r)
        assert "Files scanned" in text

    def test_violation_count_shown(self, tmp_path):
        r = self._violation_report(tmp_path)
        text = format_pr_claim_report(r)
        assert "Violations" in text

    def test_summary_in_output(self, tmp_path):
        r = self._clean_report(tmp_path)
        text = format_pr_claim_report(r)
        assert r.summary in text

    def test_violation_file_path_in_output(self, tmp_path):
        r = self._violation_report(tmp_path)
        text = format_pr_claim_report(r)
        assert "bad.md" in text

    def test_computational_notice_in_violation(self, tmp_path):
        r = self._violation_report(tmp_path)
        text = format_pr_claim_report(r)
        assert "computational" in text.lower() or "Computational" in text


# --- Added-line scanning (what a PR introduces, not what the file already says) ---

_DIFF = """\
diff --git a/docs/new.md b/docs/new.md
index 1111111..2222222 100644
--- a/docs/new.md
+++ b/docs/new.md
@@ -3,0 +4,2 @@ heading
+This peptide is a proven antimicrobial.
+A neutral added line.
@@ -9 +11 @@
-An old line that said drug candidate.
+A rewritten neutral line.
diff --git a/docs/gone.md b/docs/gone.md
deleted file mode 100644
--- a/docs/gone.md
+++ /dev/null
@@ -1 +0,0 @@
-safe in humans
diff --git a/src/mod.py b/src/mod.py
--- a/src/mod.py
+++ b/src/mod.py
@@ -0,0 +1 @@
+# a cure for everything
diff --git a/data/table.csv b/data/table.csv
--- a/data/table.csv
+++ b/data/table.csv
@@ -0,0 +1 @@
+proven,1
diff --git a/AGENTS.md b/AGENTS.md
--- a/AGENTS.md
+++ b/AGENTS.md
@@ -0,0 +1 @@
+Never write "proven".
"""


class TestParseAddedLines:
    def test_returns_added_lines_with_new_file_line_numbers(self):
        added = parse_added_lines(_DIFF)
        assert ("docs/new.md", 4, "This peptide is a proven antimicrobial.") in added
        assert ("docs/new.md", 5, "A neutral added line.") in added
        assert ("docs/new.md", 11, "A rewritten neutral line.") in added

    def test_removed_lines_and_deleted_files_are_not_returned(self):
        added = parse_added_lines(_DIFF)
        assert all("old line" not in text for _, _, text in added)
        assert all(path != "docs/gone.md" for path, _, _ in added)
        assert all(path != "/dev/null" for path, _, _ in added)

    def test_added_line_that_starts_with_plus_signs_is_kept(self):
        diff = "--- a/x.md\n+++ b/x.md\n@@ -0,0 +1,2 @@\n+++ proven +++\n+second\n"
        assert parse_added_lines(diff) == [("x.md", 1, "++ proven +++"), ("x.md", 2, "second")]

    def test_empty_diff(self):
        assert parse_added_lines("") == []


class TestCheckAddedLines:
    def test_flags_only_added_lines(self):
        report = check_added_lines(parse_added_lines(_DIFF))
        flagged = {(v.file_path, v.line_number) for v in report.violations}
        assert flagged == {("docs/new.md", 4), ("src/mod.py", 1)}
        assert not report.is_clean

    def test_one_line_can_break_two_rules(self):
        report = check_added_lines([("docs/a.md", 1, "a proven antimicrobial")])
        assert report.total_violations == 2
        assert report.files_with_violations == 1

    def test_unscannable_extension_is_ignored(self):
        report = check_added_lines([("data/table.csv", 1, "proven,1")])
        assert report.is_clean
        assert report.files_scanned == 0

    def test_allowlisted_file_is_reported_as_skipped(self):
        report = check_added_lines([("AGENTS.md", 1, 'Never write "proven".')])
        assert report.is_clean
        assert report.skipped_files == ["AGENTS.md"]
        assert report.files_scanned == 0

    def test_same_name_in_a_subfolder_is_not_allowlisted(self):
        report = check_added_lines([("docs/AGENTS.md", 1, "this is proven")])
        assert report.total_violations == 1

    def test_clean_report_counts_files(self):
        report = check_added_lines([("a.md", 1, "x"), ("a.md", 2, "y"), ("b.py", 1, "z")])
        assert report.is_clean
        assert report.files_scanned == 2
        assert "2" in report.summary

    def test_negated_phrase_is_still_flagged(self):
        # The scan is lexical: it cannot tell a warning from a claim. That is
        # why the make target is advisory and a human reads each finding.
        report = check_added_lines([("docs/a.md", 7, "This is not proven.")])
        assert report.total_violations == 1


# --- scripts/safety/check_pr_claims.py against a real git repository ---

def _load_script():
    import importlib.util

    path = Path(__file__).resolve().parents[2] / "scripts" / "safety" / "check_pr_claims.py"
    spec = importlib.util.spec_from_file_location("check_pr_claims_script", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _git(repo: Path, *args: str) -> None:
    import subprocess

    subprocess.run(
        ["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid",
         "-c", "commit.gpgsign=false", *args],
        cwd=repo, check=True, capture_output=True,
    )


@pytest.fixture
def change_repo(tmp_path, monkeypatch):
    # A git hook exports GIT_DIR, GIT_INDEX_FILE and GIT_WORK_TREE. With those
    # set, every git command below would act on the repository running the hook
    # instead of this temporary one. Remove them before any git call.
    import os

    for name in [key for key in os.environ if key.startswith("GIT_")]:
        monkeypatch.delenv(name)
    repo = tmp_path / "repo"
    (repo / "docs").mkdir(parents=True)
    (repo / "docs" / "old.md").write_text("This was already proven.\nSecond line.\n")
    _git(repo, "init", "-q", "-b", "main")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "base")
    _git(repo, "checkout", "-q", "-b", "work")
    monkeypatch.chdir(repo)
    return repo


class TestCheckPrClaimsScript:
    def test_existing_phrase_is_not_reported(self, change_repo, capsys):
        (change_repo / "docs" / "old.md").write_text(
            "This was already proven.\nSecond line.\nA neutral third line.\n"
        )
        assert _load_script().main(["--base", "main", "--fail-on-findings"]) == 0
        assert "CLEAN" in capsys.readouterr().out

    def test_committed_added_phrase_fails_in_strict_mode(self, change_repo, capsys):
        (change_repo / "docs" / "new.md").write_text("ok\nA drug candidate.\n")
        _git(change_repo, "add", "-A")
        _git(change_repo, "commit", "-q", "-m", "add")
        script = _load_script()
        assert script.main(["--base", "main", "--fail-on-findings"]) == script.EXIT_FINDINGS
        assert "docs/new.md:2" in capsys.readouterr().out

    def test_uncommitted_added_phrase_is_seen(self, change_repo, capsys):
        (change_repo / "docs" / "old.md").write_text(
            "This was already proven.\nSecond line.\nSafe in humans.\n"
        )
        script = _load_script()
        assert script.main(["--base", "main", "--fail-on-findings"]) == script.EXIT_FINDINGS
        assert "docs/old.md:3" in capsys.readouterr().out

    def test_findings_do_not_fail_without_the_strict_flag(self, change_repo, capsys):
        (change_repo / "docs" / "old.md").write_text("This was already proven.\nA cure.\n")
        assert _load_script().main(["--base", "main"]) == 0
        assert "VIOLATION" in capsys.readouterr().out

    def test_missing_base_is_not_reported_as_clean(self, change_repo, capsys):
        script = _load_script()
        assert script.main(["--base", "no-such-ref"]) == script.EXIT_NOT_RUN
        captured = capsys.readouterr()
        assert "NOT RUN" in captured.err
        assert "CLEAN" not in captured.out

    def test_fixture_repository_is_the_temporary_one(self, change_repo):
        import subprocess

        top = subprocess.run(
            ["git", "rev-parse", "--show-toplevel"], capture_output=True, text=True, check=True
        ).stdout.strip()
        assert Path(top).resolve() == change_repo.resolve()


# --- make agent-check runs the added-lines scan as an advisory step ---

class TestAgentCheckWiring:
    MAKEFILE = Path(__file__).resolve().parents[2] / "Makefile"

    def test_agent_check_depends_on_the_advisory_scan(self):
        rule = next(
            line for line in self.MAKEFILE.read_text().splitlines()
            if line.startswith("agent-check:")
        )
        assert "pr-claim-check-advisory" in rule.split(":", 1)[1].split()

    def test_advisory_target_says_not_run_instead_of_passing_silently(self):
        text = self.MAKEFILE.read_text()
        recipe = text.split("\npr-claim-check-advisory:", 1)[1].split("\n\n", 1)[0]
        assert "check_pr_claims.py" in recipe
        assert "--fail-on-findings" not in recipe
        assert "NOT RUN" in recipe
