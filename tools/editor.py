"""
Editor Tools for VSC

Provides search_replace (regex-based search and replace) with workspace
boundary enforcement.

Note: apply_patch (exact-string replacement) lives in tools/filesystem.py.
"""

import re
from pathlib import Path
from typing import Optional

from pydantic import BaseModel

from vsc_config import WORKSPACE_DIR
from tools.filesystem import _validate_path


# =============================================================================
# search_replace
# =============================================================================


class SearchReplaceInput(BaseModel):
    """Input for search_replace tool."""

    path: str
    pattern: str
    replacement: str
    flags: str = ""  # Combination of "i" (ignore case), "m" (multiline), "s" (dotall)
    count: int = 0   # 0 = replace all; N > 0 = replace at most N occurrences


class SearchReplaceOutput(BaseModel):
    """Output for search_replace tool."""

    replacements_made: int
    path: str


def search_replace(
    path: str,
    pattern: str,
    replacement: str,
    flags: str = "",
    count: int = 0,
) -> SearchReplaceOutput:
    """
    Perform regex-based search and replace on a file.

    Args:
        path: Relative or absolute path within workspace.
        pattern: Regular expression pattern to search for.
        replacement: Replacement string (supports backreferences like \\1).
        flags: Regex flags as a string — any combination of:
               "i" = ignore case (re.IGNORECASE)
               "m" = multiline (re.MULTILINE)
               "s" = dotall (re.DOTALL)
        count: Maximum number of replacements (0 = replace all, default).

    Returns:
        SearchReplaceOutput with number of replacements made and path.

    Raises:
        OutsideWorkspaceError: If path is outside workspace.
        FileNotFoundError: If file doesn't exist.
        IsADirectoryError: If path is a directory.
        re.error: If pattern is an invalid regex.
        ValueError: If an unrecognised flag letter is supplied.
    """
    resolved = _validate_path(path)

    if not resolved.exists():
        raise FileNotFoundError(f"File not found: {path}")
    if resolved.is_dir():
        raise IsADirectoryError(f"Path is a directory: {path}")

    # Build re flags bitmask
    flag_map = {"i": re.IGNORECASE, "m": re.MULTILINE, "s": re.DOTALL}
    re_flags = 0
    for ch in flags.lower():
        if ch not in flag_map:
            raise ValueError(
                f"Unrecognised flag '{ch}'. Valid flags: i (ignore case), "
                "m (multiline), s (dotall)."
            )
        re_flags |= flag_map[ch]

    compiled = re.compile(pattern, re_flags)

    original = resolved.read_text(encoding="utf-8")

    # Count occurrences before substitution so we can report accurate count
    max_subs = count if count > 0 else 0  # re.sub uses 0 as "unlimited"
    new_content, n_subs = compiled.subn(replacement, original, count=max_subs)

    resolved.write_text(new_content, encoding="utf-8")

    return SearchReplaceOutput(replacements_made=n_subs, path=str(resolved))
