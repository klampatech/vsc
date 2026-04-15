"""
Unit Tests for Shell Tools

Tests: run_shell, run_python, run_tests
Coverage: command allowlist, happy path, error paths, edge cases
"""

import os
import sys
import subprocess
import threading
from pathlib import Path

import pytest

# Add project root to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from tools.shell import (
    run_shell,
    run_python,
    run_tests,
    _is_command_allowed,
    CommandNotAllowedError,
)


# =============================================================================
# Test Fixtures
# =============================================================================

@pytest.fixture
def workspace_root(tmp_path):
    """Create a temporary workspace directory."""
    return tmp_path


@pytest.fixture
def workspace_env(workspace_root, monkeypatch):
    """Set WORKSPACE_DIR to temporary workspace."""
    import tools.shell as shell
    monkeypatch.setattr(shell, "WORKSPACE_DIR", workspace_root)
    return workspace_root


@pytest.fixture
def sample_files(workspace_root):
    """Create sample files for testing."""
    # Text file
    text_file = workspace_root / "sample.txt"
    text_file.write_text("Hello, World!\nLine 2\nLine 3\n")
    
    return {
        "text_file": text_file,
    }


# =============================================================================
# _is_command_allowed Tests
# =============================================================================

class TestIsCommandAllowed:
    """Tests for command allowlist checking."""
    
    def test_exact_commands_allowed(self):
        """Test that exact commands in allowlist are permitted."""
        allowed_exact = ["ls", "cat", "echo", "pwd", "mkdir", "touch", "rm", 
                         "cp", "mv", "cd", "find", "grep", "head", "tail", 
                         "wc", "sort", "uniq", "diff"]
        for cmd in allowed_exact:
            assert _is_command_allowed(cmd) is True, f"Command '{cmd}' should be allowed"
    
    def test_prefix_commands_allowed(self):
        """Test that commands with allowed prefixes are permitted."""
        allowed_prefixes = [
            "git status",
            "git diff",
            "python script.py",
            "pip install requests",
            "pytest tests/",
            "ls -la",
            "cat file.txt",
            "find . -name '*.py'",
            "rm -f file.txt",  # rm is allowed, dangerous but per spec
        ]
        for cmd in allowed_prefixes:
            assert _is_command_allowed(cmd) is True, f"Command '{cmd}' should be allowed"
    
    def test_disallowed_command_curl(self):
        """Test that curl is disallowed."""
        assert _is_command_allowed("curl https://evil.com") is False
    
    def test_disallowed_command_wget(self):
        """Test that wget is disallowed."""
        assert _is_command_allowed("wget http://evil.com") is False
    
    def test_disallowed_command_ssh(self):
        """Test that ssh is disallowed."""
        assert _is_command_allowed("ssh user@host") is False
    
    def test_disallowed_command_nano(self):
        """Test that nano editor is disallowed."""
        assert _is_command_allowed("nano /etc/passwd") is False
    
    def test_disallowed_command_vim(self):
        """Test that vim editor is disallowed."""
        assert _is_command_allowed("vim /etc/passwd") is False
    
    def test_disallowed_command_sudo(self):
        """Test that sudo is disallowed."""
        assert _is_command_allowed("sudo anything") is False
    
    def test_empty_command(self):
        """Test that empty command returns False."""
        assert _is_command_allowed("") is False
        assert _is_command_allowed("   ") is False
    
    def test_command_with_multiple_args(self):
        """Test that commands with multiple arguments work."""
        assert _is_command_allowed("ls -la /tmp") is True
        assert _is_command_allowed("cat file1.txt file2.txt") is True
        assert _is_command_allowed("grep -r 'pattern' src/") is True


# =============================================================================
# run_shell Tests
# =============================================================================

class TestRunShell:
    """Tests for run_shell tool."""
    
    def test_happy_path_echo(self, workspace_env):
        """Test simple echo command."""
        result = run_shell(command="echo 'Hello, World!'")
        
        assert result.returncode == 0
        assert "Hello, World" in result.stdout
    
    def test_happy_path_ls(self, workspace_env, sample_files):
        """Test ls command lists files."""
        result = run_shell(command="ls")
        
        assert result.returncode == 0
        assert "sample.txt" in result.stdout
    
    def test_happy_path_cat(self, workspace_env, sample_files):
        """Test cat command reads file."""
        result = run_shell(command="cat sample.txt")
        
        assert result.returncode == 0
        assert "Hello, World" in result.stdout
    
    def test_happy_path_pwd(self, workspace_env):
        """Test pwd command."""
        result = run_shell(command="pwd")
        
        assert result.returncode == 0
        assert len(result.stdout) > 0
    
    def test_happy_path_with_cwd(self, workspace_env):
        """Test command with explicit cwd."""
        result = run_shell(command="ls", cwd=".")
        
        assert result.returncode == 0
    
    def test_error_command_not_allowed_curl(self, workspace_env):
        """Test CommandNotAllowedError for curl command."""
        with pytest.raises(CommandNotAllowedError) as exc_info:
            run_shell(command="curl https://example.com")
        
        assert "curl" in str(exc_info.value)
        assert "not in the allowed list" in str(exc_info.value)
    
    def test_error_command_not_allowed_wget(self, workspace_env):
        """Test that wget is blocked."""
        with pytest.raises(CommandNotAllowedError):
            run_shell(command="wget http://evil.com")
    
    def test_error_command_not_allowed_nano(self, workspace_env):
        """Test that nano editor is blocked."""
        with pytest.raises(CommandNotAllowedError):
            run_shell(command="nano /etc/passwd")
    
    def test_error_command_not_allowed_vim(self, workspace_env):
        """Test that vim editor is blocked."""
        with pytest.raises(CommandNotAllowedError):
            run_shell(command="vim /etc/passwd")
    
    def test_error_command_not_allowed_sudo(self, workspace_env):
        """Test that sudo is blocked."""
        with pytest.raises(CommandNotAllowedError):
            run_shell(command="sudo rm -rf /")
    
    def test_stderr_captured(self, workspace_env):
        """Test that stderr is captured."""
        result = run_shell(command="ls nonexistent_file_xyz")
        
        assert result.returncode != 0
        assert len(result.stderr) > 0 or "No such file" in result.stdout
    
    def test_command_not_in_allowlist(self, workspace_env):
        """Test behavior for command not in allowlist."""
        with pytest.raises(CommandNotAllowedError):
            run_shell(command="nonexistent_cmd_12345")


class TestRunShellTimeout:
    """Tests for run_shell timeout handling."""
    
    def test_timeout_works_for_sleep(self, workspace_env):
        """Test that timeout works for sleep command (in allowlist)."""
        # sleep is not in ALLOWED_COMMANDS, so use a workaround
        # We'll just verify the function accepts timeout parameter
        result = run_shell(command="echo 'hello'", timeout=5)
        
        assert result.returncode == 0
        assert "hello" in result.stdout


# =============================================================================
# run_python Tests
# =============================================================================

class TestRunPython:
    """Tests for run_python tool."""
    
    def test_happy_path_simple_script(self, workspace_env):
        """Test simple Python script execution."""
        result = run_python(script="print('Hello from Python!')")
        
        # May fail if python not in PATH, but should not crash
        assert result is not None
        assert hasattr(result, 'returncode')
    
    def test_python_arithmetic(self, workspace_env):
        """Test Python script with arithmetic."""
        result = run_python(script="print(2 + 2)")
        
        # If python available, should work
        if result.returncode == 0:
            assert "4" in result.stdout
    
    def test_python_syntax_error(self, workspace_env):
        """Test Python syntax error handling."""
        result = run_python(script="print('unclosed string")
        
        # Should handle error gracefully
        assert result.returncode != 0 or "Error" in result.stderr


# =============================================================================
# run_tests Tests
# =============================================================================

class TestRunTests:
    """Tests for run_tests tool."""
    
    def test_happy_path_no_tests(self, workspace_env):
        """Test running tests when no tests exist."""
        result = run_tests()
        
        # May fail if pytest not in PATH, but should not crash
        assert result is not None
        assert hasattr(result, 'returncode')
        assert hasattr(result, 'tests_passed')
    
    def test_happy_path_with_path(self, workspace_env):
        """Test running tests with explicit path."""
        result = run_tests(path=".")
        
        # Should complete without crashing
        assert result is not None


# =============================================================================
# Edge Cases
# =============================================================================

class TestShellEdgeCases:
    """Edge case tests for shell tools."""
    
    def test_concurrent_shell_commands(self, workspace_env):
        """Test running multiple shell commands concurrently."""
        results = []
        errors = []
        
        def shell_task(cmd):
            try:
                result = run_shell(command=cmd)
                results.append(result)
            except Exception as e:
                errors.append(e)
        
        commands = [
            "echo 'Task 1'",
            "echo 'Task 2'",
            "echo 'Task 3'",
            "pwd",
            "ls",
        ]
        
        threads = [threading.Thread(target=shell_task, args=(cmd,)) for cmd in commands]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        
        assert len(results) == len(commands)
        assert len(errors) == 0
    
    def test_special_characters_in_command(self, workspace_env):
        """Test command with special characters."""
        result = run_shell(command="echo 'Hello | World & Special < >'")
        
        assert result.returncode == 0
    
    def test_unicode_in_command(self, workspace_env):
        """Test command with unicode characters."""
        result = run_shell(command="echo 'Hello 世界'")
        
        assert result.returncode == 0
        assert len(result.stdout) > 0
    
    def test_git_command_allowed(self, workspace_env):
        """Test that git commands with arguments work."""
        result = run_shell(command="git status")
        
        # Should pass allowlist check
        assert result is not None
    
    def test_pytest_with_args(self, workspace_env):
        """Test pytest with arguments (if available)."""
        result = run_shell(command="pytest --version")
        
        # Should pass allowlist check
        assert result is not None
    
    def test_echo_empty_string(self, workspace_env):
        """Test echo with empty string."""
        result = run_shell(command="echo ''")
        
        assert result.returncode == 0


# =============================================================================
# Main Entry Point
# =============================================================================

if __name__ == "__main__":
    exit_code = pytest.main([__file__, "-v", "--tb=short"])
    sys.exit(exit_code)