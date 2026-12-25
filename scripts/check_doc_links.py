"""Check that markdown links resolve to valid targets.

Every tracked Markdown document is checked, not only the ones under docs/.
Routing documents outside that directory (README.md, models/README.md,
data/README.md, handoff packets) send contributors to the governance files,
so a stale path there is exactly as misleading as one inside docs/.

Directory links are valid navigation when the link label describes a route.
They are not valid when the label names a file: that usually means a moved
source-of-truth document was replaced by a parent-directory link.

Link text inside fenced code blocks is not excluded, and heading anchors are
not verified; this checks link targets only.
"""
from __future__ import annotations
import os
import re
import subprocess
import sys
from pathlib import Path

REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
# Directories that hold copies of other projects' documents.
UNTRACKED_SKIP = {".git", "node_modules", ".venv", "venv", "site-packages", "build", "dist"}


def _markdown_files(root: Path) -> list[Path]:
    """Return the Markdown documents Git tracks under root, else every *.md."""
    # A Git hook exports GIT_DIR, GIT_INDEX_FILE and GIT_WORK_TREE; left in
    # place they would make this list the hook's repository, not root.
    environment = {name: value for name, value in os.environ.items() if not name.startswith("GIT_")}
    try:
        listing = subprocess.run(
            ["git", "-C", str(root), "ls-files", "-z", "*.md"],
            capture_output=True, text=True, check=True, env=environment,
        )
    except (OSError, subprocess.SubprocessError):
        listing = None
    if listing is not None:
        tracked = sorted(root / name for name in listing.stdout.split("\0") if name)
        if tracked:
            return tracked
    return sorted(
        path for path in root.rglob("*.md")
        if not UNTRACKED_SKIP.intersection(path.parts)
    )


def _is_internal(link: str) -> bool:
    return not link.startswith(("http://", "https://", "mailto:", "#", "ftp://"))


def _looks_like_file_label(label: str) -> bool:
    """Return whether a Markdown label presents itself as a file."""
    clean_label = label.strip().strip("`")
    return Path(clean_label).suffix.lower() in {".md", ".json", ".yaml", ".yml", ".toml", ".py"}


def _label(md: Path, root: Path) -> str:
    """Name a document relative to the repository, however the root was given."""
    for base in (REPOSITORY_ROOT, root, root.parent):
        try:
            return str(md.resolve().relative_to(base.resolve()))
        except ValueError:
            continue
    return str(md)


def check_links(root_dir: str | None = None) -> dict:
    root = Path(root_dir) if root_dir is not None else REPOSITORY_ROOT
    if not root.exists():
        return {"error": f"Not found: {root_dir}"}
    pattern = re.compile(r"\[([^\]]+)\]\(([^)]+)\)")
    broken = []
    checked = 0
    for md in _markdown_files(root):
        # A tracked document can be absent from the working tree; whether it
        # should exist is a different check from where its links point.
        if not md.is_file():
            continue
        for text, link in pattern.findall(md.read_text(encoding="utf-8", errors="replace")):
            if not _is_internal(link):
                continue
            target = link.split("#")[0]
            if not target:
                continue
            rp = (md.parent / target).resolve()
            if not rp.exists():
                broken.append({"file": _label(md, root), "link": link, "text": text,
                               "reason": "missing_target"})
            elif rp.is_dir() and _looks_like_file_label(text):
                broken.append({"file": _label(md, root), "link": link, "text": text,
                               "reason": "file_label_points_to_directory"})
        checked += 1
    return {"checked": checked, "broken": broken, "count": len(broken)}


def main() -> int:
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--max-errors", type=int, default=0,
                        help="Exit 3 only if broken count exceeds this")
    parser.add_argument("--warn-only", action="store_true",
                        help="Print broken links but always exit 0")
    args = parser.parse_args()

    result = check_links()
    if "error" in result:
        print(result["error"], file=sys.stderr)
        return 2
    print(f"Files: {result['checked']}, Broken: {result['count']}")
    for b in result["broken"]:
        reason = b.get("reason", "invalid_target")
        print(f"  ❌ {b['file']}: '{b['text']}' -> {b['link']} ({reason})")
    if args.warn_only:
        return 0
    if result["count"] > args.max_errors:
        return 3
    return 0


if __name__ == "__main__":
    sys.exit(main())
