"""CLI commands must do their work or fail loudly, never exit 0 in silence.

Two handlers had lost their bodies: ``simulation-registry`` printed nothing
unless ``--show`` was given, and ``roadmap-sync-check`` returned without
validating anything, so an invalid entry "passed".
"""

import ast
import json
from pathlib import Path

import pytest

from openamp_foundry.cli.main import main
from openamp_foundry.simulation.module_registry import (
    SIMULATION_MODULE_REGISTRY,
    list_module_entries,
)

ROOT = Path(__file__).parents[2]
COMMANDS_DIR = ROOT / "src" / "openamp_foundry" / "cli" / "commands"

VALID_SYNC_ENTRY = {
    "item_id": "J8",
    "phase": "J",
    "description": "Add roadmap-to-issue sync checklist",
    "priority": "B",
    "sync_status": "synced",
    "issue_number": 807,
}


def _registry_json(capsys, *extra: str) -> dict:
    rc = main(["simulation-registry", "--format", "json", *extra])
    assert rc == 0
    return json.loads(capsys.readouterr().out)


class TestSimulationRegistryListing:
    def test_default_listing_names_every_module(self, capsys):
        rc = main(["simulation-registry"])
        out = capsys.readouterr().out
        assert rc == 0
        for entry in SIMULATION_MODULE_REGISTRY:
            assert entry.module_id in out

    def test_list_flag_matches_makefile_target(self, capsys):
        rc = main(["simulation-registry", "--list"])
        assert rc == 0
        assert "Simulation Module Registry" in capsys.readouterr().out

    def test_text_listing_keeps_dry_lab_disclaimer(self, capsys):
        main(["simulation-registry"])
        out = capsys.readouterr().out
        assert "Dry-lab only" in out
        assert "does not" in out

    def test_json_listing_has_all_modules_and_summary(self, capsys):
        data = _registry_json(capsys)
        ids = [m["module_id"] for m in data["modules"]]
        assert ids == [e.module_id for e in SIMULATION_MODULE_REGISTRY]
        assert data["summary"]["total"] == len(SIMULATION_MODULE_REGISTRY)
        assert all("evidence_label" in m for m in data["modules"])

    @pytest.mark.parametrize(
        "status", ["active", "experimental", "deprecated", "unavailable"]
    )
    def test_status_filter_is_applied(self, capsys, status):
        data = _registry_json(capsys, "--status", status)
        expected = [e.module_id for e in list_module_entries(status=status)]
        assert [m["module_id"] for m in data["modules"]] == expected
        assert all(m["status"] == status for m in data["modules"])

    def test_min_evidence_filter_is_applied(self, capsys):
        levels = sorted({e.evidence_level for e in SIMULATION_MODULE_REGISTRY})
        cutoff = levels[-1]
        data = _registry_json(capsys, "--min-evidence", str(cutoff))
        expected = [
            e.module_id for e in list_module_entries(min_evidence_level=cutoff)
        ]
        assert [m["module_id"] for m in data["modules"]] == expected
        assert all(m["evidence_level"] >= cutoff for m in data["modules"])

    def test_both_filters_combine(self, capsys):
        entry = SIMULATION_MODULE_REGISTRY[0]
        data = _registry_json(
            capsys,
            "--status", entry.status,
            "--min-evidence", str(entry.evidence_level + 1),
        )
        expected = [
            e.module_id
            for e in list_module_entries(
                status=entry.status, min_evidence_level=entry.evidence_level + 1
            )
        ]
        assert [m["module_id"] for m in data["modules"]] == expected
        assert entry.module_id not in expected

    def test_filter_matching_nothing_says_so_in_text(self, capsys):
        rc = main(["simulation-registry", "--min-evidence", "6"])
        out = capsys.readouterr().out
        assert rc == 0
        if not list_module_entries(min_evidence_level=6):
            assert "No modules match" in out

    @pytest.mark.parametrize("level", ["0", "7", "-1"])
    def test_min_evidence_outside_ladder_is_an_error(self, capsys, level):
        rc = main(["simulation-registry", "--min-evidence", level])
        out = capsys.readouterr().out
        assert rc == 3
        assert json.loads(out)["status"] == "error"

    def test_show_still_works(self, capsys):
        entry = SIMULATION_MODULE_REGISTRY[0]
        rc = main(["simulation-registry", "--show", entry.module_id])
        assert rc == 0
        assert entry.name in capsys.readouterr().out


class TestRoadmapSyncCheck:
    def _run(self, capsys, entry, *extra: str):
        payload = entry if isinstance(entry, str) else json.dumps(entry)
        rc = main(["roadmap-sync-check", "--entry-json", payload, *extra])
        return rc, capsys.readouterr().out

    def test_valid_entry_passes_and_says_so(self, capsys):
        rc, out = self._run(capsys, VALID_SYNC_ENTRY)
        assert rc == 0
        assert "PASS" in out
        assert "J8" in out

    def test_invalid_entry_fails(self, capsys):
        bad = {**VALID_SYNC_ENTRY, "phase": "not-a-phase", "priority": "Z"}
        rc, out = self._run(capsys, bad)
        assert rc == 3
        assert "FAIL" in out
        assert "ERROR" in out

    def test_entry_missing_required_fields_fails(self, capsys):
        rc, out = self._run(capsys, {"item_id": "J8"})
        assert rc == 3
        assert "FAIL" in out

    def test_json_format_reports_result(self, capsys):
        rc, out = self._run(capsys, VALID_SYNC_ENTRY, "--format", "json")
        data = json.loads(out)
        assert rc == 0
        assert data["passed"] is True
        assert data["item_id"] == "J8"

    def test_json_format_reports_failure(self, capsys):
        bad = {**VALID_SYNC_ENTRY, "sync_status": "unknown-status"}
        rc, out = self._run(capsys, bad, "--format", "json")
        data = json.loads(out)
        assert rc == 3
        assert data["passed"] is False
        assert data["errors"]

    def test_malformed_json_is_a_usage_error(self, capsys):
        rc, out = self._run(capsys, "{not json")
        assert rc == 2
        assert json.loads(out)["status"] == "error"

    def test_non_object_json_is_a_usage_error(self, capsys):
        rc, out = self._run(capsys, "[1, 2]")
        assert rc == 2
        assert json.loads(out)["status"] == "error"


def _is_docstring(node: ast.stmt) -> bool:
    return (
        isinstance(node, ast.Expr)
        and isinstance(node.value, ast.Constant)
        and isinstance(node.value.value, str)
    )


def _empty_handlers() -> list[str]:
    empty = []
    for path in sorted(COMMANDS_DIR.glob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in tree.body:
            if not isinstance(node, ast.FunctionDef) or not node.name.startswith("_run_"):
                continue
            work = [
                s for s in node.body
                if not _is_docstring(s) and not isinstance(s, ast.Pass)
            ]
            if not work:
                empty.append(f"{path.name}:{node.lineno} {node.name}")
    return empty


def test_no_command_handler_is_an_empty_stub():
    """A handler with no statements returns None, which the CLI reports as success."""
    assert COMMANDS_DIR.is_dir()
    assert _empty_handlers() == []
