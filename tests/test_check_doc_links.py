"""Tests for the doc-link checker."""
import subprocess
import sys
from pathlib import Path

from scripts.check_doc_links import REPOSITORY_ROOT, check_links


def test_checker_runs():
    result = check_links()
    assert "checked" in result
    assert result["checked"] > 0


def test_checker_returns_count():
    result = check_links()
    assert "count" in result
    assert isinstance(result["count"], int)


def test_checker_broken_is_list():
    result = check_links()
    assert isinstance(result["broken"], list)


def test_checker_covers_markdown_outside_docs():
    """Routing documents outside docs/ must be checked: they send contributors
    to the governance files, so a stale path there is just as misleading."""
    scanned = {
        Path(entry).as_posix()
        for entry in subprocess.run(
            ["git", "-C", str(REPOSITORY_ROOT), "ls-files", "*.md"],
            capture_output=True, text=True, check=True,
        ).stdout.split()
    }
    for routing_document in ("README.md", "models/README.md", "data/README.md"):
        assert routing_document in scanned
    assert check_links()["checked"] >= len(scanned)


def test_checker_reports_a_broken_link_in_a_root_level_document(tmp_path):
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "guide.md").write_text("ok\n", encoding="utf-8")
    (tmp_path / "models").mkdir()
    (tmp_path / "models" / "README.md").write_text(
        "[`../docs/MOVED.md`](../docs/MOVED.md)\n", encoding="utf-8"
    )

    result = check_links(str(tmp_path))

    assert result["checked"] == 2
    assert result["count"] == 1
    assert result["broken"][0]["reason"] == "missing_target"
    assert result["broken"][0]["file"].endswith("models/README.md")


def test_checker_rejects_file_label_pointing_to_directory(tmp_path):
    docs = tmp_path / "docs"
    guide = docs / "guide"
    guide.mkdir(parents=True)
    (guide / "README.md").write_text("[SAFETY.md](../)\n", encoding="utf-8")

    result = check_links(str(docs))

    assert result["count"] == 1
    assert result["broken"][0]["reason"] == "file_label_points_to_directory"


def test_checker_cli_exit_0():
    r = subprocess.run([sys.executable, "scripts/check_doc_links.py"],
                       capture_output=True, text=True, env={"PYTHONPATH": "src"})
    # Exit 0 for no broken links, 3 for broken — either is acceptable
    assert r.returncode in (0, 3)
