"""
Unit Tests for scripts/init_workspace.py

Coverage: directory creation, seed file generation, idempotency, CLI argument
parsing, error cases.  Target ≥ 90% line coverage of scripts/init_workspace.py.
"""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

# Make project root importable
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from scripts.init_workspace import init_workspace, WORKSPACE_DIRECTORIES


# =============================================================================
# Fixtures
# =============================================================================


@pytest.fixture()
def empty_ws(tmp_path):
    """Return a fresh empty temporary directory."""
    return tmp_path


@pytest.fixture()
def initialised_ws(tmp_path):
    """Return a workspace that has already been initialised."""
    init_workspace(tmp_path)
    return tmp_path


# =============================================================================
# Directory structure
# =============================================================================


class TestDirectoryStructure:

    def test_all_required_directories_created(self, empty_ws):
        """Every directory listed in WORKSPACE_DIRECTORIES must exist after init."""
        init_workspace(empty_ws)
        for rel in WORKSPACE_DIRECTORIES:
            assert (empty_ws / rel).is_dir(), f"Missing directory: {rel}"

    def test_vsc_subdirs_present(self, empty_ws):
        """Critical .vsc sub-directories are created."""
        init_workspace(empty_ws)
        for sub in ("checkpoints", "memory", "logs", "reviews", "handoffs", "prompts"):
            assert (empty_ws / ".vsc" / sub).is_dir()

    def test_project_dirs_present(self, empty_ws):
        """src, tests, docs, specs, tools directories exist."""
        init_workspace(empty_ws)
        for d in ("src", "tests", "docs", "specs", "tools"):
            assert (empty_ws / d).is_dir()


# =============================================================================
# Seed files
# =============================================================================


class TestSeedFiles:

    def test_goal_md_created(self, empty_ws):
        """GOAL.md is created with placeholder content."""
        init_workspace(empty_ws)
        goal = empty_ws / "GOAL.md"
        assert goal.is_file()
        assert "Project Goal" in goal.read_text()

    def test_spec_md_created(self, empty_ws):
        """SPEC.md is created with skeleton content."""
        init_workspace(empty_ws)
        spec = empty_ws / "SPEC.md"
        assert spec.is_file()
        assert "Specification" in spec.read_text()

    def test_state_json_created(self, empty_ws):
        """`.vsc/state.json` is created and is valid JSON with IDLE phase."""
        init_workspace(empty_ws)
        state_file = empty_ws / ".vsc" / "state.json"
        assert state_file.is_file()
        state = json.loads(state_file.read_text())
        assert state["phase"] == "IDLE"
        assert "created_at" in state
        assert "feature_requests" in state

    def test_company_md_created(self, empty_ws):
        """.vsc/company.md is created with convention content."""
        init_workspace(empty_ws)
        company = empty_ws / ".vsc" / "company.md"
        assert company.is_file()
        content = company.read_text()
        assert "Company Conventions" in content


# =============================================================================
# Idempotency
# =============================================================================


class TestIdempotency:

    def test_second_run_does_not_raise(self, initialised_ws):
        """Calling init_workspace twice on the same directory does not raise."""
        init_workspace(initialised_ws)  # should not raise

    def test_second_run_preserves_existing_files(self, initialised_ws):
        """Existing files are not overwritten on subsequent runs."""
        goal = initialised_ws / "GOAL.md"
        custom = "My Custom Goal Text\n"
        goal.write_text(custom, encoding="utf-8")

        init_workspace(initialised_ws)

        assert goal.read_text() == custom, "GOAL.md should not be overwritten"

    def test_second_run_preserves_state_json(self, initialised_ws):
        """Custom state.json content survives re-initialisation."""
        state_file = initialised_ws / ".vsc" / "state.json"
        custom_state = {"phase": "SPEC_IN_PROGRESS", "custom": True}
        state_file.write_text(json.dumps(custom_state), encoding="utf-8")

        init_workspace(initialised_ws)

        result = json.loads(state_file.read_text())
        assert result["phase"] == "SPEC_IN_PROGRESS"
        assert result.get("custom") is True

    def test_existing_dirs_not_re_created(self, initialised_ws):
        """A pre-existing directory listing is unchanged after second init."""
        src = initialised_ws / "src"
        sentinel = src / "sentinel.py"
        sentinel.write_text("# sentinel\n")

        init_workspace(initialised_ws)

        assert sentinel.is_file(), "sentinel.py should not be removed"


# =============================================================================
# CLI invocation
# =============================================================================


class TestCLI:

    def test_cli_runs_with_workspace_flag(self, empty_ws):
        """CLI succeeds when --workspace points to a valid directory."""
        result = subprocess.run(
            [sys.executable, "scripts/init_workspace.py", "--workspace", str(empty_ws)],
            capture_output=True,
            text=True,
            cwd=Path(__file__).parent.parent,
        )
        assert result.returncode == 0, result.stderr
        assert "Done" in result.stdout

    def test_cli_default_to_cwd(self, tmp_path):
        """CLI without --workspace defaults to current directory."""
        script = Path(__file__).parent.parent / "scripts" / "init_workspace.py"
        result = subprocess.run(
            [sys.executable, str(script)],
            capture_output=True,
            text=True,
            cwd=str(tmp_path),
        )
        assert result.returncode == 0, result.stderr
        assert (tmp_path / ".vsc").is_dir()

    def test_cli_nonexistent_workspace_exits_nonzero(self, tmp_path):
        """CLI exits with non-zero status when workspace does not exist."""
        result = subprocess.run(
            [sys.executable, "scripts/init_workspace.py",
             "--workspace", str(tmp_path / "ghost")],
            capture_output=True,
            text=True,
            cwd=Path(__file__).parent.parent,
        )
        assert result.returncode != 0

    def test_cli_file_as_workspace_exits_nonzero(self, tmp_path):
        """CLI exits with non-zero status when workspace is a file."""
        f = tmp_path / "a_file.txt"
        f.write_text("data")
        result = subprocess.run(
            [sys.executable, "scripts/init_workspace.py",
             "--workspace", str(f)],
            capture_output=True,
            text=True,
            cwd=Path(__file__).parent.parent,
        )
        assert result.returncode != 0


# =============================================================================
# Main
# =============================================================================

if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-v", "--tb=short"]))
