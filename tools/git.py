"""
Git Tools for VSC

Provides safe git operations with workspace boundary enforcement.
All operations are executed within the WORKSPACE_DIR context.
"""

import subprocess
from pathlib import Path
from typing import Optional

from pydantic import BaseModel

from vsc_config import WORKSPACE_DIR


class OutsideWorkspaceError(Exception):
    """Raised when an operation targets a path outside WORKSPACE_DIR."""

    def __init__(self, path: str, workspace: Path):
        self.path = path
        self.workspace = workspace
        super().__init__(
            f"Path '{path}' is outside workspace '{workspace}'. "
            "All filesystem operations must be within the workspace."
        )


def _validate_path(path: str) -> Path:
    """
    Validate that a path is within WORKSPACE_DIR.

    Args:
        path: The path to validate (can be relative or absolute).

    Returns:
        The resolved absolute Path.

    Raises:
        OutsideWorkspaceError: If the path resolves outside WORKSPACE_DIR.
    """
    resolved = (WORKSPACE_DIR / path).resolve()
    try:
        resolved.relative_to(WORKSPACE_DIR.resolve())
    except ValueError:
        raise OutsideWorkspaceError(path, WORKSPACE_DIR)
    return resolved


def _run_git_command(args: list[str], cwd: Optional[str] = None) -> dict:
    """
    Run a git command and return the result.

    Args:
        args: Git command arguments (e.g., ['status', '--porcelain']).
        cwd: Working directory (default: WORKSPACE_DIR).

    Returns:
        Dict with stdout, stderr, returncode.
    """
    work_dir = WORKSPACE_DIR if cwd is None else _validate_path(cwd)

    result = subprocess.run(
        ["git"] + args,
        capture_output=True,
        text=True,
        cwd=str(work_dir),
    )

    return {
        "stdout": result.stdout,
        "stderr": result.stderr,
        "returncode": result.returncode,
    }


# =============================================================================
# Git Status Tool
# =============================================================================

class GitStatusOutput(BaseModel):
    """Output for git_status tool."""

    stdout: str
    stderr: str
    returncode: int
    branch: Optional[str] = None
    is_clean: bool = False
    staged_files: list[str] = []
    unstaged_files: list[str] = []
    untracked_files: list[str] = []


def git_status(cwd: Optional[str] = None) -> GitStatusOutput:
    """
    Get git status of the repository.

    Args:
        cwd: Working directory for git operation (default: WORKSPACE_DIR).

    Returns:
        GitStatusOutput with status details including branch, clean state,
        and file lists.
    """
    result = _run_git_command(["status", "--porcelain"], cwd=cwd)

    # Parse branch
    branch_result = _run_git_command(["branch", "--show-current"], cwd=cwd)
    branch = branch_result["stdout"].strip() or None

    # Parse porcelain output
    staged: list[str] = []
    unstaged: list[str] = []
    untracked: list[str] = []

    for line in result["stdout"].strip().splitlines():
        if not line:
            continue
        index_state = line[0] if len(line) > 0 else " "
        worktree_state = line[1] if len(line) > 1 else " "
        filepath = line[3:].strip() if len(line) > 3 else ""

        if filepath:
            if index_state == "?" and worktree_state == "?":
                untracked.append(filepath)
            elif index_state in ("A", "M", "D", "R", "C"):
                staged.append(filepath)
            else:
                unstaged.append(filepath)

    is_clean = len(staged) == 0 and len(unstaged) == 0 and len(untracked) == 0

    return GitStatusOutput(
        stdout=result["stdout"],
        stderr=result["stderr"],
        returncode=result["returncode"],
        branch=branch,
        is_clean=is_clean,
        staged_files=staged,
        unstaged_files=unstaged,
        untracked_files=untracked,
    )


# =============================================================================
# Git Branch Tool
# =============================================================================

class GitBranchOutput(BaseModel):
    """Output for git_branch tool."""

    stdout: str
    stderr: str
    returncode: int
    current_branch: Optional[str] = None
    all_branches: list[str] = []


def git_branch(cwd: Optional[str] = None) -> GitBranchOutput:
    """
    List all git branches.

    Args:
        cwd: Working directory for git operation (default: WORKSPACE_DIR).

    Returns:
        GitBranchOutput with current branch and all branches.
    """
    # Get current branch
    current_result = _run_git_command(["branch", "--show-current"], cwd=cwd)
    current_branch = current_result["stdout"].strip() or None

    # Get all branches
    all_result = _run_git_command(["branch", "-a"], cwd=cwd)
    all_branches = [
        b.strip().replace("* ", "") 
        for b in all_result["stdout"].strip().splitlines() 
        if b.strip()
    ]

    return GitBranchOutput(
        stdout=all_result["stdout"],
        stderr=all_result["stderr"],
        returncode=all_result["returncode"],
        current_branch=current_branch,
        all_branches=all_branches,
    )


# =============================================================================
# Git Checkout Tool
# =============================================================================

class GitCheckoutOutput(BaseModel):
    """Output for git_checkout tool."""

    stdout: str
    stderr: str
    returncode: int
    branch: str


def git_checkout(branch: str, cwd: Optional[str] = None, create: bool = False) -> GitCheckoutOutput:
    """
    Checkout a git branch.

    Args:
        branch: Branch name to checkout.
        cwd: Working directory for git operation (default: WORKSPACE_DIR).
        create: If True, create the branch before checking it out.

    Returns:
        GitCheckoutOutput with operation result and branch name.
    """
    args = ["checkout"]
    if create:
        args.extend(["-b"])
    args.append(branch)

    result = _run_git_command(args, cwd=cwd)

    return GitCheckoutOutput(
        stdout=result["stdout"],
        stderr=result["stderr"],
        returncode=result["returncode"],
        branch=branch,
    )


# =============================================================================
# Git Add Tool
# =============================================================================

class GitAddOutput(BaseModel):
    """Output for git_add tool."""

    stdout: str
    stderr: str
    returncode: int
    files_added: list[str]


def git_add(files: list[str], cwd: Optional[str] = None) -> GitAddOutput:
    """
    Add files to the git staging area.

    Args:
        files: List of file paths to add.
        cwd: Working directory for git operation (default: WORKSPACE_DIR).

    Returns:
        GitAddOutput with operation result and list of added files.
    """
    args = ["add"] + files
    result = _run_git_command(args, cwd=cwd)

    return GitAddOutput(
        stdout=result["stdout"],
        stderr=result["stderr"],
        returncode=result["returncode"],
        files_added=files if result["returncode"] == 0 else [],
    )


# =============================================================================
# Git Commit Tool
# =============================================================================

class GitCommitOutput(BaseModel):
    """Output for git_commit tool."""

    stdout: str
    stderr: str
    returncode: int
    message: str
    commit_hash: Optional[str] = None


def git_commit(message: str, cwd: Optional[str] = None, allow_empty: bool = False) -> GitCommitOutput:
    """
    Commit staged changes.

    Args:
        message: Commit message.
        cwd: Working directory for git operation (default: WORKSPACE_DIR).
        allow_empty: If True, allow empty commits.

    Returns:
        GitCommitOutput with operation result, message, and commit hash.
    """
    args = ["commit"]
    if allow_empty:
        args.append("--allow-empty")
    args.extend(["-m", message])

    result = _run_git_command(args, cwd=cwd)

    # Try to extract commit hash
    commit_hash = None
    if result["returncode"] == 0:
        # Get the hash of the most recent commit
        hash_result = _run_git_command(["rev-parse", "HEAD"], cwd=cwd)
        if hash_result["returncode"] == 0:
            commit_hash = hash_result["stdout"].strip()

    return GitCommitOutput(
        stdout=result["stdout"],
        stderr=result["stderr"],
        returncode=result["returncode"],
        message=message,
        commit_hash=commit_hash,
    )


# =============================================================================
# Git Log Tool
# =============================================================================

class GitLogOutput(BaseModel):
    """Output for git_log tool."""

    stdout: str
    stderr: str
    returncode: int
    commits: list[dict] = []


def git_log(
    max_count: int = 10,
    cwd: Optional[str] = None,
    oneline: bool = False,
) -> GitLogOutput:
    """
    Get git commit log.

    Args:
        max_count: Maximum number of commits to return (default: 10).
        cwd: Working directory for git operation (default: WORKSPACE_DIR).
        oneline: If True, use one-line format.

    Returns:
        GitLogOutput with operation result and list of commits.
    """
    args = ["log", f"--max-count={max_count}"]
    if oneline:
        args.append("--oneline")

    result = _run_git_command(args, cwd=cwd)

    # Parse commits
    commits: list[dict] = []
    if result["returncode"] == 0:
        if oneline:
            # Parse one-line format: "hash message"
            for line in result["stdout"].strip().splitlines():
                if line:
                    parts = line.split(" ", 1)
                    if len(parts) == 2:
                        commits.append({
                            "hash": parts[0],
                            "message": parts[1],
                        })
        else:
            # Parse full format
            current_commit: dict = {}
            for line in result["stdout"].strip().splitlines():
                if line.startswith("commit "):
                    if current_commit:
                        commits.append(current_commit)
                    current_commit = {"hash": line[7:].strip()}
                elif line.startswith("    ") and "message" not in current_commit:
                    current_commit["message"] = line[4:].strip()
                elif line.startswith("Author:"):
                    current_commit["author"] = line[7:].strip()
                elif line.startswith("Date:"):
                    current_commit["date"] = line[7:].strip()
                elif line and "message" in current_commit:
                    current_commit["message"] = (current_commit.get("message", "") + " " + line.strip()).strip()
            if current_commit:
                commits.append(current_commit)

    return GitLogOutput(
        stdout=result["stdout"],
        stderr=result["stderr"],
        returncode=result["returncode"],
        commits=commits,
    )
