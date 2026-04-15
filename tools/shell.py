"""
Shell Tools for VSC

Provides safe shell command execution with command allowlist enforcement.
"""

import subprocess
import shlex
from typing import Optional, List

from pydantic import BaseModel

from vsc_config import WORKSPACE_DIR


# Command allowlist for run_shell
# Format: exact commands or prefix patterns
ALLOWED_COMMANDS = {
    "ls",
    "cat",
    "echo",
    "pwd",
    "mkdir",
    "touch",
    "rm",
    "cp",
    "mv",
    "cd",
    "find",
    "grep",
    "head",
    "tail",
    "wc",
    "sort",
    "uniq",
    "diff",
    "git",
    "python",
    "pip",
    "pytest",
    "ruff",
}

ALLOWED_PREFIXES = ["git ", "python ", "pip ", "pytest ", "ruff ", "ls ", "cat ", "find "]


class CommandNotAllowedError(Exception):
    """Raised when a shell command is not in the allowlist."""

    def __init__(self, command: str):
        self.command = command
        super().__init__(
            f"Command '{command}' is not in the allowed list. "
            "Only predefined commands are permitted for safety."
        )


class RunShellInput(BaseModel):
    """Input for run_shell tool."""

    command: str
    cwd: Optional[str] = None
    timeout: Optional[int] = 30


class RunShellOutput(BaseModel):
    """Output for run_shell tool."""

    stdout: str
    stderr: str
    returncode: int
    command: str


def _is_command_allowed(command: str) -> bool:
    """
    Check if a command is in the allowlist.

    Args:
        command: The full command string to check.

    Returns:
        True if allowed, False otherwise.
    """
    parts = shlex.split(command)
    if not parts:
        return False

    cmd = parts[0]

    # Check exact match
    if cmd in ALLOWED_COMMANDS:
        return True

    # Check prefix match (for commands with args like "git status")
    for prefix in ALLOWED_PREFIXES:
        if command.startswith(prefix):
            return True

    return False


def run_shell(command: str, cwd: Optional[str] = None, timeout: int = 30) -> RunShellOutput:
    """
    Execute a shell command from the allowlist.

    Args:
        command: Shell command to execute.
        cwd: Working directory (default: WORKSPACE_DIR).
        timeout: Timeout in seconds (default: 30).

    Returns:
        RunShellOutput with stdout, stderr, returncode, and command.

    Raises:
        CommandNotAllowedError: If command is not in allowlist.
        subprocess.TimeoutExpired: If command exceeds timeout.
    """
    if not _is_command_allowed(command):
        raise CommandNotAllowedError(command)

    work_dir = WORKSPACE_DIR if cwd is None else WORKSPACE_DIR / cwd

    try:
        result = subprocess.run(
            command,
            shell=True,
            cwd=str(work_dir),
            capture_output=True,
            text=True,
            timeout=timeout,
        )
        return RunShellOutput(
            stdout=result.stdout,
            stderr=result.stderr,
            returncode=result.returncode,
            command=command
        )
    except subprocess.TimeoutExpired as e:
        return RunShellOutput(
            stdout=e.stdout.decode() if e.stdout else "",
            stderr=f"Command timed out after {timeout} seconds",
            returncode=-1,
            command=command
        )


class RunPythonInput(BaseModel):
    """Input for run_python tool."""

    script: str
    timeout: Optional[int] = 30


class RunPythonOutput(BaseModel):
    """Output for run_python tool."""

    stdout: str
    stderr: str
    returncode: int


def run_python(script: str, timeout: int = 30) -> RunPythonOutput:
    """
    Execute inline Python script.

    Args:
        script: Python code to execute.
        timeout: Timeout in seconds (default: 30).

    Returns:
        RunPythonOutput with stdout, stderr, and returncode.
    """
    try:
        result = subprocess.run(
            ["python3", "-c", script],
            capture_output=True,
            text=True,
            timeout=timeout,
            cwd=str(WORKSPACE_DIR),
        )
        return RunPythonOutput(
            stdout=result.stdout,
            stderr=result.stderr,
            returncode=result.returncode
        )
    except subprocess.TimeoutExpired as e:
        return RunPythonOutput(
            stdout="",
            stderr=f"Script timed out after {timeout} seconds",
            returncode=-1
        )


class RunTestsInput(BaseModel):
    """Input for run_tests tool."""

    path: Optional[str] = None
    pytest_args: Optional[str] = ""


class RunTestsOutput(BaseModel):
    """Output for run_tests tool."""

    stdout: str
    stderr: str
    returncode: int
    tests_passed: int
    tests_failed: int
    tests_error: int


def run_tests(path: Optional[str] = None, pytest_args: str = "") -> RunTestsOutput:
    """
    Run pytest on specified path or entire test directory.

    Args:
        path: Test file or directory (default: TESTS_DIR).
        pytest_args: Additional pytest arguments as string.

    Returns:
        RunTestsOutput with stdout, stderr, returncode, and test counts.
    """
    cmd_parts = ["pytest"]
    if path:
        cmd_parts.append(path)
    if pytest_args:
        cmd_parts.extend(shlex.split(pytest_args))
    cmd_parts.extend(["-v", "--tb=short"])

    command = " ".join(cmd_parts)

    try:
        result = subprocess.run(
            command,
            shell=True,
            capture_output=True,
            text=True,
            timeout=120,
            cwd=str(WORKSPACE_DIR),
        )
    except subprocess.TimeoutExpired:
        return RunTestsOutput(
            stdout="",
            stderr="Test execution timed out after 120 seconds",
            returncode=-1,
            tests_passed=0,
            tests_failed=0,
            tests_error=0
        )

    # Parse pytest output for test counts
    passed = failed = errors = 0

    # Simple parsing of pytest summary line like "3 passed, 1 failed"
    for line in result.stdout.splitlines() + result.stderr.splitlines():
        if "passed" in line:
            parts = line.split()
            for i, p in enumerate(parts):
                if p == "passed":
                    try:
                        passed = int(parts[i - 1])
                    except (ValueError, IndexError):
                        pass
        if "failed" in line:
            parts = line.split()
            for i, p in enumerate(parts):
                if p == "failed":
                    try:
                        failed = int(parts[i - 1])
                    except (ValueError, IndexError):
                        pass
        if "error" in line:
            parts = line.split()
            for i, p in enumerate(parts):
                if p == "error":
                    try:
                        errors = int(parts[i - 1])
                    except (ValueError, IndexError):
                        pass

    return RunTestsOutput(
        stdout=result.stdout,
        stderr=result.stderr,
        returncode=result.returncode,
        tests_passed=passed,
        tests_failed=failed,
        tests_error=errors
    )