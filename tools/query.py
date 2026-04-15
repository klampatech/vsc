"""
Query Tools for VSC

Provides grep (regex search) and find_files (glob matching) with workspace
boundary enforcement.
"""

import re
from pathlib import Path
from typing import Optional

from pydantic import BaseModel

from vsc_config import WORKSPACE_DIR
from tools.filesystem import _validate_path, OutsideWorkspaceError


# =============================================================================
# grep
# =============================================================================


class GrepMatch(BaseModel):
    """A single grep match."""

    file: str
    line_number: int
    line: str


class GrepInput(BaseModel):
    """Input for grep tool."""

    pattern: str
    path: str = "."
    recursive: bool = True
    ignore_case: bool = False
    include: Optional[str] = None  # glob filter like "*.py"


class GrepOutput(BaseModel):
    """Output for grep tool."""

    matches: list[GrepMatch]
    match_count: int
    files_searched: int


def grep(
    pattern: str,
    path: str = ".",
    recursive: bool = True,
    ignore_case: bool = False,
    include: Optional[str] = None,
) -> GrepOutput:
    """
    Search for a regex pattern in files within the workspace.

    Args:
        pattern: Regular expression pattern to search for.
        path: File or directory to search (default: workspace root).
        recursive: If True, search subdirectories recursively.
        ignore_case: If True, perform case-insensitive matching.
        include: Optional glob pattern to filter files (e.g. "*.py").

    Returns:
        GrepOutput with list of matches, total match count, files searched.

    Raises:
        OutsideWorkspaceError: If path is outside workspace.
        re.error: If pattern is an invalid regex.
        NotADirectoryError: If path is a file-like argument used with recursive.
    """
    resolved = _validate_path(path)

    flags = re.IGNORECASE if ignore_case else 0
    compiled = re.compile(pattern, flags)

    matches: list[GrepMatch] = []
    files_searched = 0

    def _search_file(file_path: Path) -> None:
        nonlocal files_searched
        files_searched += 1
        try:
            text = file_path.read_text(encoding="utf-8", errors="replace")
        except (OSError, PermissionError):
            return
        for lineno, line in enumerate(text.splitlines(), start=1):
            if compiled.search(line):
                matches.append(
                    GrepMatch(
                        file=str(file_path.relative_to(WORKSPACE_DIR)),
                        line_number=lineno,
                        line=line,
                    )
                )

    if resolved.is_file():
        # Skip binary files
        try:
            sample = resolved.read_bytes()[:1024]
            if b"\x00" not in sample:
                _search_file(resolved)
        except OSError:
            pass
    elif resolved.is_dir():
        glob_pattern = f"**/{include}" if include else "**/*"
        if recursive:
            candidates = resolved.glob(glob_pattern) if include else resolved.rglob("*")
        else:
            candidates = resolved.glob(include or "*")

        for candidate in candidates:
            if candidate.is_file():
                # Skip binary-likely files by checking for null bytes sample
                try:
                    sample = candidate.read_bytes()[:1024]
                    if b"\x00" in sample:
                        continue
                except OSError:
                    continue
                _search_file(candidate)
    else:
        raise FileNotFoundError(f"Path not found: {path}")

    return GrepOutput(
        matches=matches,
        match_count=len(matches),
        files_searched=files_searched,
    )


# =============================================================================
# find_files
# =============================================================================


class FindFilesInput(BaseModel):
    """Input for find_files tool."""

    pattern: str
    path: str = "."
    recursive: bool = True


class FindFilesOutput(BaseModel):
    """Output for find_files tool."""

    files: list[str]
    count: int


def find_files(
    pattern: str,
    path: str = ".",
    recursive: bool = True,
) -> FindFilesOutput:
    """
    Find files matching a glob pattern within the workspace.

    Args:
        pattern: Glob pattern to match (e.g. "*.py", "**/*.md").
        path: Directory to search (default: workspace root).
        recursive: If True, use recursive glob (**). Defaults to True.

    Returns:
        FindFilesOutput with list of matching relative paths and count.

    Raises:
        OutsideWorkspaceError: If path is outside workspace.
        NotADirectoryError: If path is not a directory.
    """
    resolved = _validate_path(path)

    if not resolved.exists():
        raise FileNotFoundError(f"Directory not found: {path}")
    if not resolved.is_dir():
        raise NotADirectoryError(f"Path is not a directory: {path}")

    if recursive and "**" not in pattern:
        # Wrap pattern for recursive matching if ** not already present
        glob_pattern = f"**/{pattern}"
    else:
        glob_pattern = pattern

    if recursive:
        raw_matches = resolved.glob(glob_pattern)
    else:
        raw_matches = resolved.glob(pattern)

    files = sorted(
        str(p.relative_to(WORKSPACE_DIR))
        for p in raw_matches
        if p.is_file()
    )

    return FindFilesOutput(files=files, count=len(files))
