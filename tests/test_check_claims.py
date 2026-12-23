"""Tests for the claim-language scanner."""

import subprocess
import sys
import tempfile
from pathlib import Path

from scripts.safety.check_claims import scan_file, scan_docs


def _write_tmp(path: Path, content: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content)
    return path


def test_clean_text_no_findings(tmp_path):
    f = _write_tmp(tmp_path / "clean.md", "This is a computationally nominated candidate.")
    result = scan_file(f)
    assert len(result) == 0


def test_risky_text_flagged(tmp_path):
    f = _write_tmp(tmp_path / "risky.md", "This is a drug candidate.")
    result = scan_file(f)
    assert len(result) >= 1


def test_multiple_patterns(tmp_path):
    f = _write_tmp(tmp_path / "bad.md", "proven antimicrobial\ndrug candidate")
    result = scan_file(f)
    assert len(result) >= 2


def test_scanner_runs_on_docs():
    result = scan_docs(docs_dir="docs")
    assert result["files_scanned"] > 0
    assert "total_findings" in result


def test_allowlist_excludes(tmp_path):
    f = _write_tmp(tmp_path / "AGENTS.md", "proven antimicrobial")
    result = scan_docs(docs_dir=str(tmp_path))
    assert result["total_findings"] == 0


def test_cli_runs():
    r = subprocess.run(
        [sys.executable, "scripts/safety/check_claims.py", "--path", "docs"],
        capture_output=True, text=True,
        env={"PYTHONPATH": "src"},
    )
    assert r.returncode == 0


def test_allowlist_is_path_relative_not_bare_name(tmp_path):
    """A nested file sharing an allowlisted file's name must still be scanned.

    The repo keeps several per-directory AGENTS.md files under docs/. A
    bare-name allowlist exempts every one of them from the claim scan, which
    silently widens an exemption that was meant for a single file.
    """
    _write_tmp(tmp_path / "AGENTS.md", "proven antimicrobial")
    _write_tmp(tmp_path / "research" / "AGENTS.md", "proven antimicrobial")
    result = scan_docs(docs_dir=str(tmp_path), allowlist=["AGENTS.md"])
    flagged = {f["file"] for f in result["findings"]}
    assert result["skipped_files"] == ["AGENTS.md"]
    assert [p for p in flagged if p.endswith("research/AGENTS.md")]
    assert not [p for p in flagged if p.endswith("tmp/AGENTS.md")]
    assert result["files_scanned"] == 1


def test_allowlist_accepts_nested_relative_path(tmp_path):
    _write_tmp(tmp_path / "evidence" / "CLAIM_REVIEW_CHECKLIST.md", "drug candidate")
    result = scan_docs(
        docs_dir=str(tmp_path), allowlist=["evidence/CLAIM_REVIEW_CHECKLIST.md"]
    )
    assert result["total_findings"] == 0
    assert result["files_skipped"] == 1
    assert result["skipped_files"] == ["evidence/CLAIM_REVIEW_CHECKLIST.md"]


def test_files_scanned_excludes_skipped_files(tmp_path):
    """The report must not count exempted files as scanned."""
    _write_tmp(tmp_path / "clean.md", "a computationally nominated candidate")
    _write_tmp(tmp_path / "exempt.md", "drug candidate")
    result = scan_docs(docs_dir=str(tmp_path), allowlist=["exempt.md"])
    assert result["files_scanned"] == 1
    assert result["files_skipped"] == 1
    assert result["total_findings"] == 0


def test_default_allowlist_entries_exist():
    """Every default exemption must name a real file, or it is dead config."""
    from scripts.safety.check_claims import ALLOWLIST

    missing = [entry for entry in ALLOWLIST if not (Path("docs") / entry).is_file()]
    assert missing == [], f"ALLOWLIST names paths that do not exist under docs/: {missing}"
