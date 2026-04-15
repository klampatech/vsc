"""
Tests for Coder Workflow - Branch Creation, Test Execution, and CHANGES_REQUESTED Handling

These tests verify:
1. Branch creation before work
2. Test execution before commit
3. Git commit with [CODE] prefix
4. Handling CHANGES_REQUESTED feedback loop

Run with: python -m pytest tests/test_coder_workflow.py -v
"""

import os
import sys
import tempfile
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

# Add project root to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


# =============================================================================
# Test Coder Agent Tools
# =============================================================================

class TestCoderAgentTools:
    """Tests for coder agent tool wrappers."""

    def test_git_add_wrapper(self, tmp_path):
        """Test git_add tool wrapper."""
        from vsc.agents import git_add
        
        # Create a git repo
        import subprocess
        subprocess.run(["git", "init"], cwd=tmp_path, capture_output=True, check=True)
        subprocess.run(
            ["git", "config", "user.email", "test@example.com"],
            cwd=tmp_path, capture_output=True
        )
        subprocess.run(
            ["git", "config", "user.name", "Test User"],
            cwd=tmp_path, capture_output=True
        )
        
        # Create a test file
        test_file = tmp_path / "test.py"
        test_file.write_text("# Test file\n")
        
        # Mock WORKSPACE_DIR
        with patch("tools.git.WORKSPACE_DIR", tmp_path):
            result = git_add(["test.py"])
        
        assert "Added" in result
        assert "1 file(s)" in result

    def test_git_commit_wrapper_valid_message(self, tmp_path):
        """Test git_commit wrapper with valid [CODE] message."""
        from vsc.agents import git_commit
        
        # Create a git repo
        import subprocess
        subprocess.run(["git", "init"], cwd=tmp_path, capture_output=True, check=True)
        subprocess.run(
            ["git", "config", "user.email", "test@example.com"],
            cwd=tmp_path, capture_output=True
        )
        subprocess.run(
            ["git", "config", "user.name", "Test User"],
            cwd=tmp_path, capture_output=True
        )
        
        # Create and add a file
        test_file = tmp_path / "test.py"
        test_file.write_text("# Test file\n")
        
        with patch("tools.git.WORKSPACE_DIR", tmp_path):
            from tools.git import git_add
            git_add(["test.py"])
            
            result = git_commit("[CODE] Add test file")
        
        assert "Committed" in result
        assert "[CODE] Add test file" in result

    def test_git_commit_wrapper_invalid_message(self, tmp_path):
        """Test git_commit wrapper rejects invalid messages."""
        from vsc.agents import git_commit
        
        result = git_commit("Invalid commit message without prefix")
        
        assert "Invalid commit message" in result
        assert "CODE" in result

    def test_create_branch_wrapper(self, tmp_path):
        """Test create_branch tool wrapper."""
        from vsc.agents import create_branch
        
        # Create a git repo with initial commit
        import subprocess
        subprocess.run(["git", "init"], cwd=tmp_path, capture_output=True, check=True)
        subprocess.run(
            ["git", "config", "user.email", "test@example.com"],
            cwd=tmp_path, capture_output=True
        )
        subprocess.run(
            ["git", "config", "user.name", "Test User"],
            cwd=tmp_path, capture_output=True
        )
        readme = tmp_path / "README.md"
        readme.write_text("# Test\n")
        subprocess.run(["git", "add", "README.md"], cwd=tmp_path, capture_output=True)
        subprocess.run(
            ["git", "commit", "-m", "Initial commit"],
            cwd=tmp_path, capture_output=True
        )
        
        with patch("tools.git.WORKSPACE_DIR", tmp_path):
            result = create_branch("feature/test-branch")
        
        assert "Created and switched to branch: feature/test-branch" in result


# =============================================================================
# Test Coder Instructions
# =============================================================================

class TestCoderInstructions:
    """Tests that verify coder instructions contain required elements."""

    def test_coder_instructions_mention_branch_creation(self):
        """Test that CODER_INSTRUCTIONS mention branch creation."""
        from vsc.agents import CODER_INSTRUCTIONS
        
        assert "create_branch" in CODER_INSTRUCTIONS
        assert "Create a feature branch" in CODER_INSTRUCTIONS

    def test_coder_instructions_mention_test_execution(self):
        """Test that CODER_INSTRUCTIONS mandate test execution before commit."""
        from vsc.agents import CODER_INSTRUCTIONS
        
        assert "run_tests" in CODER_INSTRUCTIONS
        assert "Tests MUST pass before committing" in CODER_INSTRUCTIONS

    def test_coder_instructions_mention_code_prefix(self):
        """Test that CODER_INSTRUCTIONS mention [CODE] prefix."""
        from vsc.agents import CODER_INSTRUCTIONS
        
        assert "[CODE]" in CODER_INSTRUCTIONS

    def test_coder_instructions_mention_changes_requested(self):
        """Test that CODER_INSTRUCTIONS handle CHANGES_REQUESTED feedback."""
        from vsc.agents import CODER_INSTRUCTIONS
        
        assert "CHANGES_REQUESTED" in CODER_INSTRUCTIONS
        assert "reviewer" in CODER_INSTRUCTIONS.lower()


# =============================================================================
# Test Reviewer Instructions
# =============================================================================

class TestReviewerInstructions:
    """Tests that verify reviewer instructions for CHANGES_REQUESTED."""

    def test_reviewer_instructions_mention_changes_requested(self):
        """Test that REVIEWER_INSTRUCTIONS explain CHANGES_REQUESTED handling."""
        from vsc.agents import REVIEWER_INSTRUCTIONS
        
        assert "CHANGES_REQUESTED" in REVIEWER_INSTRUCTIONS
        assert "pipeline will automatically route back" in REVIEWER_INSTRUCTIONS.lower()

    def test_reviewer_instructions_require_specific_feedback(self):
        """Test that reviewer is told to provide specific feedback."""
        from vsc.agents import REVIEWER_INSTRUCTIONS
        
        assert "specific" in REVIEWER_INSTRUCTIONS.lower()
        assert "actionable" in REVIEWER_INSTRUCTIONS.lower()


# =============================================================================
# Test Pipeline CHANGES_REQUESTED Handling
# =============================================================================

class TestPipelineChangesRequested:
    """Tests for pipeline handling of CHANGES_REQUESTED verdicts."""

    def test_gate_manager_stores_reviewer_feedback(self):
        """Test that GateManager stores reviewer feedback for CHANGES_REQUESTED."""
        from vsc.gates import GateManager, GateType, GateDecision
        
        manager = GateManager()
        
        # Simulate CHANGES_REQUESTED
        request_id = "test_123"
        manager.create_request(
            gate_type=GateType.REJECTION_ESCALATION,
            request_id=request_id,
            data={"reason": "Test"},
            description="Test",
        )
        manager.respond(request_id, GateDecision.CHANGES_REQUESTED, feedback="Fix the login bug")
        
        assert manager.state.rejection_escalation == GateDecision.CHANGES_REQUESTED
        assert "login bug" in str(manager.state.last_reviewer_feedback)

    def test_pipeline_updates_phase_for_changes_requested(self):
        """Test that pipeline updates phase when CHANGES_REQUESTED is received."""
        from vsc.pipeline import PipelinePhase
        
        # This tests the phase state machine
        assert PipelinePhase.REVIEW_CHANGES_REQUESTED == "REVIEW_CHANGES_REQUESTED"


# =============================================================================
# Test Git Commit Message Format
# =============================================================================

class TestGitCommitFormat:
    """Tests for git commit message format verification."""

    def test_code_prefix_required(self):
        """Test that [CODE] prefix is required."""
        from vsc.reviewer_logic import verify_commit_message_format
        
        is_valid, error = verify_commit_message_format("[CODE] Add feature", "vsc")
        assert is_valid
        
        is_valid, error = verify_commit_message_format("Add feature", "vsc")
        assert not is_valid
        assert "CODE" in error

    def test_code_prefix_case_sensitive(self):
        """Test that [CODE] prefix is case sensitive."""
        from vsc.reviewer_logic import verify_commit_message_format
        
        is_valid, _ = verify_commit_message_format("[CODE] Add feature", "vsc")
        assert is_valid
        
        is_valid, _ = verify_commit_message_format("[code] Add feature", "vsc")
        assert not is_valid

    def test_empty_message_rejected(self):
        """Test that empty commit messages are rejected."""
        from vsc.reviewer_logic import verify_commit_message_format
        
        is_valid, error = verify_commit_message_format("", "vsc")
        assert not is_valid


# =============================================================================
# Integration Test - Full Coder Workflow
# =============================================================================

class TestFullCoderWorkflow:
    """Integration test for the coder workflow with git operations."""

    def test_coder_workflow_creates_branch_and_commits(self, tmp_path):
        """Test that coder workflow creates branch, runs tests, and commits."""
        import subprocess
        
        # Initialize git repo
        subprocess.run(["git", "init"], cwd=tmp_path, capture_output=True, check=True)
        subprocess.run(
            ["git", "config", "user.email", "test@example.com"],
            cwd=tmp_path, capture_output=True
        )
        subprocess.run(
            ["git", "config", "user.name", "Test User"],
            cwd=tmp_path, capture_output=True
        )
        
        # Create initial commit
        readme = tmp_path / "README.md"
        readme.write_text("# Project\n")
        subprocess.run(["git", "add", "README.md"], cwd=tmp_path, capture_output=True)
        subprocess.run(
            ["git", "commit", "-m", "Initial commit"],
            cwd=tmp_path, capture_output=True
        )
        
        # Create src and tests directories
        src_dir = tmp_path / "src"
        tests_dir = tmp_path / "tests"
        src_dir.mkdir()
        tests_dir.mkdir()
        
        # Create SPEC.md
        spec = tmp_path / "SPEC.md"
        spec.write_text("""
# Feature: Calculator

## Requirements
- [ ] Add function that adds two numbers
- [ ] Add function that subtracts two numbers

## Acceptance Criteria
- add(2, 3) returns 5
- subtract(5, 3) returns 2
        """)
        
        # Create implementation
        impl = src_dir / "calculator.py"
        impl.write_text('''
def add(a: int, b: int) -> int:
    """Add two numbers."""
    return a + b

def subtract(a: int, b: int) -> int:
    """Subtract two numbers."""
    return a - b
''')
        
        # Create test
        test_file = tests_dir / "test_calculator.py"
        test_file.write_text('''
import sys
sys.path.insert(0, str(__file__).rsplit("/", 2)[0] + "/src")
from calculator import add, subtract

def test_add():
    assert add(2, 3) == 5

def test_subtract():
    assert subtract(5, 3) == 2
''')
        
        # Add an __init__.py to make it a package
        (src_dir / "__init__.py").write_text("")
        (tests_dir / "__init__.py").write_text("")
        
        # Now simulate the coder workflow
        with patch("tools.git.WORKSPACE_DIR", tmp_path):
            from vsc.agents import create_branch, git_add, git_commit
            
            # Step 1: Create branch
            branch_result = create_branch("feature/calculator")
            assert "Created and switched" in branch_result
            
            # Step 2: Run tests (should pass)
            from tools.shell import run_tests
            test_result = run_tests(str(tests_dir))
            assert test_result.tests_passed == 2
            assert test_result.tests_failed == 0
            
            # Step 3: Add files
            add_result = git_add(["src/calculator.py", "tests/test_calculator.py"])
            assert "Added" in add_result
            
            # Step 4: Commit with [CODE] prefix
            commit_result = git_commit("[CODE] Implement calculator feature")
            assert "Committed" in commit_result
            
            # Verify commit exists
            from tools.git import git_log
            log_result = git_log(max_count=5, oneline=True)
            messages = [c.get("message", "") for c in log_result.commits]
            assert any("[CODE]" in msg for msg in messages)


# =============================================================================
# Run Tests
# =============================================================================

if __name__ == "__main__":
    exit_code = pytest.main([__file__, "-v", "--tb=short"])
    sys.exit(exit_code)
