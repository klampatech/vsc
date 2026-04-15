"""
VSC Tool Layer

Provides filesystem, shell, editor, and git tools for agent use.
All tools enforce workspace boundary checks.
"""

from tools.filesystem import (
    read_file,
    write_file,
    apply_patch,
    delete_file,
    create_directory,
    list_directory,
    file_exists,
    get_file_hash,
    OutsideWorkspaceError,
)
from tools.shell import run_shell, run_python, run_tests
from tools.query import grep, find_files
from tools.editor import search_replace
from tools.git import (
    git_status,
    git_branch,
    git_checkout,
    git_add,
    git_commit,
    git_log,
)

__all__ = [
    # Filesystem tools
    "read_file",
    "write_file",
    "apply_patch",
    "delete_file",
    "create_directory",
    "list_directory",
    "file_exists",
    "get_file_hash",
    "OutsideWorkspaceError",
    # Shell tools
    "run_shell",
    "run_python",
    "run_tests",
    # Query tools
    "grep",
    "find_files",
    # Editor tools
    "search_replace",
    # Git tools
    "git_status",
    "git_branch",
    "git_checkout",
    "git_add",
    "git_commit",
    "git_log",
]