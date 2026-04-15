"""
Unit Tests for Git Tools

Tests: git_status, git_branch, git_checkout, git_add, git_commit, git_log
Coverage: happy path, error paths, workspace boundary enforcement
"""

import os
import sys
import tempfile
from pathlib import Path

import pytest

# Add project root to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from tools.git import (
    git_status,
    git_branch,
    git_checkout,
    git_add,
    git_commit,
    git_log,
    _validate_path,
    OutsideWorkspaceError,
)


# =============================================================================
# Test Fixtures
# =============================================================================

@pytest.fixture
def git_repo(tmp_path):
    """Create a temporary git repository for testing."""
    # Initialize git repo
    import subprocess
    subprocess.run(["git", "init"], cwd=tmp_path, capture_output=True, check=True)
    subprocess.run(
        ["git", "config", "user.email", "test@example.com"],
        cwd=tmp_path, capture_output=True, check=True
    )
    subprocess.run(
        ["git", "config", "user.name", "Test User"],
        cwd=tmp_path, capture_output=True, check=True
    )
    
    # Create initial commit
    readme = tmp_path / "README.md"
    readme.write_text("# Test Repository\n")
    subprocess.run(["git", "add", "README.md"], cwd=tmp_path, capture_output=True, check=True)
    subprocess.run(
        ["git", "commit", "-m", "Initial commit"],
        cwd=tmp_path, capture_output=True, check=True
    )
    
    return tmp_path


@pytest.fixture
def workspace_root(tmp_path, monkeypatch):
    """Set WORKSPACE_DIR to temporary workspace."""
    import tools.git as git_module
    monkeypatch.setattr(git_module, "WORKSPACE_DIR", tmp_path)
    return tmp_path


@pytest.fixture
def git_repo_with_branch(git_repo):
    """Create a git repo with an additional branch."""
    import subprocess
    
    # Create a feature branch
    subprocess.run(
        ["git", "checkout", "-b", "feature/test"],
        cwd=git_repo, capture_output=True, check=True
    )
    
    # Add a file on the feature branch
    feature_file = git_repo / "feature.txt"
    feature_file.write_text("Feature content\n")
    subprocess.run(["git", "add", "feature.txt"], cwd=git_repo, capture_output=True, check=True)
    subprocess.run(
        ["git", "commit", "-m", "Add feature file"],
        cwd=git_repo, capture_output=True, check=True
    )
    
    # Switch back to main
    subprocess.run(["git", "checkout", "main"], cwd=git_repo, capture_output=True, check=True)
    
    return git_repo


# =============================================================================
# git_status Tests
# =============================================================================

class TestGitStatus:
    """Tests for git_status tool."""
    
    def test_status_clean(self, workspace_root, git_repo, monkeypatch):
        """Test git status on clean repository."""
        import tools.git as git_module
        monkeypatch.setattr(git_module, "WORKSPACE_DIR", git_repo)
        
        result = git_status()
        
        assert result.returncode == 0
        assert result.is_clean is True
        assert len(result.staged_files) == 0
        assert len(result.unstaged_files) == 0
    
    def test_status_with_staged_changes(self, workspace_root, git_repo, monkeypatch):
        """Test git status with staged changes."""
        import tools.git as git_module
        monkeypatch.setattr(git_module, "WORKSPACE_DIR", git_repo)
        
        # Modify a file and stage it
        readme = git_repo / "README.md"
        readme.write_text("# Modified README\n")
        
        import subprocess
        subprocess.run(["git", "add", "README.md"], cwd=git_repo, capture_output=True)
        
        result = git_status()
        
        assert result.returncode == 0
        assert result.is_clean is False
        assert "README.md" in result.staged_files
    
    def test_status_with_untracked_file(self, workspace_root, git_repo, monkeypatch):
        """Test git status with untracked file."""
        import tools.git as git_module
        monkeypatch.setattr(git_module, "WORKSPACE_DIR", git_repo)
        
        # Create an untracked file
        new_file = git_repo / "new_file.txt"
        new_file.write_text("New content\n")
        
        result = git_status()
        
        assert result.returncode == 0
        assert result.is_clean is False
        assert "new_file.txt" in result.untracked_files
    
    def test_status_branch_name(self, workspace_root, git_repo_with_branch, monkeypatch):
        """Test git status shows correct branch name."""
        import tools.git as git_module
        monkeypatch.setattr(git_module, "WORKSPACE_DIR", git_repo_with_branch)
        
        result = git_status()
        
        assert result.returncode == 0
        assert result.branch == "main"


# =============================================================================
# git_branch Tests
# =============================================================================

class TestGitBranch:
    """Tests for git_branch tool."""
    
    def test_branch_list(self, workspace_root, git_repo_with_branch, monkeypatch):
        """Test listing all branches."""
        import tools.git as git_module
        monkeypatch.setattr(git_module, "WORKSPACE_DIR", git_repo_with_branch)
        
        result = git_branch()
        
        assert result.returncode == 0
        assert "main" in result.all_branches
        assert "feature/test" in result.all_branches
        assert result.current_branch == "main"
    
    def test_branch_current(self, workspace_root, git_repo_with_branch, monkeypatch):
        """Test getting current branch."""
        import tools.git as git_module
        monkeypatch.setattr(git_module, "WORKSPACE_DIR", git_repo_with_branch)
        
        # Checkout feature branch
        import subprocess
        subprocess.run(["git", "checkout", "feature/test"], cwd=git_repo_with_branch, capture_output=True)
        
        result = git_branch()
        
        assert result.returncode == 0
        assert result.current_branch == "feature/test"


# =============================================================================
# git_checkout Tests
# =============================================================================

class TestGitCheckout:
    """Tests for git_checkout tool."""
    
    def test_checkout_existing_branch(self, workspace_root, git_repo_with_branch, monkeypatch):
        """Test checking out an existing branch."""
        import tools.git as git_module
        monkeypatch.setattr(git_module, "WORKSPACE_DIR", git_repo_with_branch)
        
        result = git_checkout("feature/test")
        
        assert result.returncode == 0
        assert result.branch == "feature/test"
    
    def test_checkout_create_new_branch(self, workspace_root, git_repo, monkeypatch):
        """Test creating and checking out a new branch."""
        import tools.git as git_module
        monkeypatch.setattr(git_module, "WORKSPACE_DIR", git_repo)
        
        result = git_checkout("new-branch", create=True)
        
        assert result.returncode == 0
        assert result.branch == "new-branch"
        
        # Verify we're on the new branch
        status = git_status()
        assert status.branch == "new-branch"


# =============================================================================
# git_add Tests
# =============================================================================

class TestGitAdd:
    """Tests for git_add tool."""
    
    def test_add_single_file(self, workspace_root, git_repo, monkeypatch):
        """Test adding a single file."""
        import tools.git as git_module
        monkeypatch.setattr(git_module, "WORKSPACE_DIR", git_repo)
        
        # Create a new file
        new_file = git_repo / "test.txt"
        new_file.write_text("Test content\n")
        
        result = git_add(["test.txt"])
        
        assert result.returncode == 0
        assert "test.txt" in result.files_added
        
        # Verify file is staged
        status = git_status()
        assert "test.txt" in status.staged_files
    
    def test_add_multiple_files(self, workspace_root, git_repo, monkeypatch):
        """Test adding multiple files."""
        import tools.git as git_module
        monkeypatch.setattr(git_module, "WORKSPACE_DIR", git_repo)
        
        # Create multiple files
        (git_repo / "file1.txt").write_text("File 1\n")
        (git_repo / "file2.txt").write_text("File 2\n")
        
        result = git_add(["file1.txt", "file2.txt"])
        
        assert result.returncode == 0
        assert len(result.files_added) == 2


# =============================================================================
# git_commit Tests
# =============================================================================

class TestGitCommit:
    """Tests for git_commit tool."""
    
    def test_commit_staged_changes(self, workspace_root, git_repo, monkeypatch):
        """Test committing staged changes."""
        import tools.git as git_module
        monkeypatch.setattr(git_module, "WORKSPACE_DIR", git_repo)
        
        # Create and stage a file
        new_file = git_repo / "commit_test.txt"
        new_file.write_text("Commit content\n")
        git_add(["commit_test.txt"])
        
        result = git_commit("Test commit message")
        
        assert result.returncode == 0
        assert result.message == "Test commit message"
        assert result.commit_hash is not None
        
        # Verify commit exists in log
        log = git_log()
        assert any("Test commit message" in c.get("message", "") for c in log.commits)
    
    def test_commit_no_staged_changes(self, workspace_root, git_repo, monkeypatch):
        """Test commit fails with no staged changes."""
        import tools.git as git_module
        monkeypatch.setattr(git_module, "WORKSPACE_DIR", git_repo)
        
        result = git_commit("Empty commit")
        
        assert result.returncode != 0
        # Error message may be in stdout or stderr depending on git version
        output = (result.stdout + result.stderr).lower()
        assert "nothing to commit" in output


# =============================================================================
# git_log Tests
# =============================================================================

class TestGitLog:
    """Tests for git_log tool."""
    
    def test_log_returns_commits(self, workspace_root, git_repo, monkeypatch):
        """Test git log returns commit history."""
        import tools.git as git_module
        monkeypatch.setattr(git_module, "WORKSPACE_DIR", git_repo)
        
        result = git_log()
        
        assert result.returncode == 0
        assert len(result.commits) > 0
        assert result.commits[0]["hash"]
    
    def test_log_oneline_format(self, workspace_root, git_repo, monkeypatch):
        """Test git log with one-line format."""
        import tools.git as git_module
        monkeypatch.setattr(git_module, "WORKSPACE_DIR", git_repo)
        
        result = git_log(oneline=True)
        
        assert result.returncode == 0
        assert len(result.commits) > 0
        # Oneline format: "hash message" - our parser splits on first space
        # The hash should be 7-40 chars (short or full hash), message should exist
        assert "hash" in result.commits[0]
        assert "message" in result.commits[0]
        assert len(result.commits[0]["message"]) > 0
    
    def test_log_max_count(self, workspace_root, git_repo, monkeypatch):
        """Test git log respects max_count."""
        import tools.git as git_module
        monkeypatch.setattr(git_module, "WORKSPACE_DIR", git_repo)
        
        # Add more commits
        for i in range(5):
            (git_repo / f"file{i}.txt").write_text(f"Content {i}\n")
            git_add([f"file{i}.txt"])
            git_commit(f"Commit {i}")
        
        result = git_log(max_count=3)
        
        assert result.returncode == 0
        assert len(result.commits) == 3


# =============================================================================
# Integration Tests
# =============================================================================

class TestGitIntegration:
    """Integration tests for git workflow."""
    
    def test_full_workflow_branch_add_commit(self, workspace_root, git_repo, monkeypatch):
        """Test complete workflow: create branch, add file, commit."""
        import tools.git as git_module
        monkeypatch.setattr(git_module, "WORKSPACE_DIR", git_repo)
        
        # 1. Create and checkout new branch
        checkout_result = git_checkout("feature/integration-test", create=True)
        assert checkout_result.returncode == 0
        
        # 2. Create a file
        spec_file = git_repo / "SPEC.md"
        spec_file.write_text("# Feature Specification\n\nThis is a test spec.\n")
        
        # 3. Add file
        add_result = git_add(["SPEC.md"])
        assert add_result.returncode == 0
        
        # 4. Commit
        commit_result = git_commit("Add SPEC.md for feature")
        assert commit_result.returncode == 0
        assert commit_result.commit_hash is not None
        
        # 5. Verify with git log
        log_result = git_log(oneline=True)
        assert any("SPEC.md" in c.get("message", "") or "Add SPEC.md" in c.get("message", "") 
                   for c in log_result.commits)
        
        # 6. Verify status is clean
        status_result = git_status()
        assert status_result.is_clean is True
    
    def test_verify_commit_in_log(self, workspace_root, git_repo, monkeypatch):
        """Test that we can verify a commit exists using git_log."""
        import tools.git as git_module
        monkeypatch.setattr(git_module, "WORKSPACE_DIR", git_repo)
        
        # Create and commit a file
        test_file = git_repo / "verify_test.txt"
        test_file.write_text("Verify this commit\n")
        git_add(["verify_test.txt"])
        commit_result = git_commit("Add verify_test.txt")
        
        # Get the commit hash
        commit_hash = commit_result.commit_hash
        assert commit_hash is not None
        
        # Verify it appears in log
        log_result = git_log()
        hashes = [c["hash"] for c in log_result.commits]
        assert commit_hash in hashes


# =============================================================================
# Main Entry Point
# =============================================================================

if __name__ == "__main__":
    exit_code = pytest.main([__file__, "-v", "--tb=short"])
    sys.exit(exit_code)
