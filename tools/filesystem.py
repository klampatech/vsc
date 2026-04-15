"""
Filesystem Tools for VSC

Provides safe filesystem access with workspace boundary enforcement.
All paths are validated against WORKSPACE_DIR before operations.
"""

import hashlib
import os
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


class ReadFileInput(BaseModel):
    """Input for read_file tool."""

    path: str
    offset: Optional[int] = None
    limit: Optional[int] = None


class ReadFileOutput(BaseModel):
    """Output for read_file tool."""

    content: str
    bytes_read: int
    path: str


def read_file(path: str, offset: Optional[int] = None, limit: Optional[int] = None) -> ReadFileOutput:
    """
    Read file contents with optional offset and limit.

    Args:
        path: Relative or absolute path within workspace.
        offset: Starting byte offset (None for start of file).
        limit: Maximum bytes to read (None for entire file).

    Returns:
        ReadFileOutput with content, bytes_read, and path.

    Raises:
        OutsideWorkspaceError: If path is outside workspace.
        FileNotFoundError: If file doesn't exist.
        IsADirectoryError: If path is a directory.
    """
    resolved = _validate_path(path)

    if not resolved.exists():
        raise FileNotFoundError(f"File not found: {path}")

    if resolved.is_dir():
        raise IsADirectoryError(f"Path is a directory: {path}")

    with open(resolved, "rb") as f:
        if offset is not None:
            f.seek(offset)
        data = f.read(limit) if limit else f.read()

    # Try to decode as text, fall back to binary representation
    try:
        content = data.decode("utf-8")
    except UnicodeDecodeError:
        # Return hex representation for binary files
        content = data.hex()

    return ReadFileOutput(
        content=content,
        bytes_read=len(data),
        path=str(resolved)
    )


class WriteFileInput(BaseModel):
    """Input for write_file tool."""

    path: str
    content: str
    append: bool = False


class WriteFileOutput(BaseModel):
    """Output for write_file tool."""

    bytes_written: int
    path: str


def write_file(path: str, content: str, append: bool = False) -> WriteFileOutput:
    """
    Write content to a file (creates or overwrites).

    Args:
        path: Relative or absolute path within workspace.
        content: Text content to write.
        append: If True, append to existing file instead of overwriting.

    Returns:
        WriteFileOutput with bytes_written and path.

    Raises:
        OutsideWorkspaceError: If path is outside workspace.
        IsADirectoryError: If path is a directory.
    """
    resolved = _validate_path(path)

    if resolved.is_dir():
        raise IsADirectoryError(f"Path is a directory: {path}")

    # Create parent directories if needed
    resolved.parent.mkdir(parents=True, exist_ok=True)

    mode = "ab" if append else "wb"
    with open(resolved, mode) as f:
        if isinstance(content, str):
            content = content.encode("utf-8")
        f.write(content)

    return WriteFileOutput(
        bytes_written=len(content),
        path=str(resolved)
    )


class ApplyPatchInput(BaseModel):
    """Input for apply_patch tool."""

    path: str
    old_text: str
    new_text: str


class ApplyPatchOutput(BaseModel):
    """Output for apply_patch tool."""

    bytes_replaced: int
    path: str


def apply_patch(path: str, old_text: str, new_text: str) -> ApplyPatchOutput:
    """
    Replace exact old_text with new_text in a file (string-based, not regex).

    Args:
        path: Relative or absolute path within workspace.
        old_text: Exact text to find and replace.
        new_text: Replacement text.

    Returns:
        ApplyPatchOutput with bytes_replaced and path.

    Raises:
        OutsideWorkspaceError: If path is outside workspace.
        FileNotFoundError: If file doesn't exist.
        ValueError: If old_text not found in file.
    """
    resolved = _validate_path(path)

    if not resolved.exists():
        raise FileNotFoundError(f"File not found: {path}")

    if resolved.is_dir():
        raise IsADirectoryError(f"Path is a directory: {path}")

    with open(resolved, "r", encoding="utf-8") as f:
        original = f.read()

    if old_text not in original:
        raise ValueError(
            f"old_text not found in file '{path}'. "
            "Text must match exactly (no regex, no whitespace tolerance)."
        )

    new_content = original.replace(old_text, new_text, 1)  # Replace only first occurrence

    with open(resolved, "w", encoding="utf-8") as f:
        f.write(new_content)

    return ApplyPatchOutput(
        bytes_replaced=len(new_text.encode("utf-8")) - len(old_text.encode("utf-8")),
        path=str(resolved)
    )


class DeleteFileInput(BaseModel):
    """Input for delete_file tool."""

    path: str
    recursive: bool = False


class DeleteFileOutput(BaseModel):
    """Output for delete_file tool."""

    deleted: bool
    path: str


def delete_file(path: str, recursive: bool = False) -> DeleteFileOutput:
    """
    Delete a file or directory.

    Args:
        path: Relative or absolute path within workspace.
        recursive: If True, allow deletion of non-empty directories.

    Returns:
        DeleteFileOutput with deleted status and path.

    Raises:
        OutsideWorkspaceError: If path is outside workspace.
        FileNotFoundError: If file doesn't exist.
        OSError: If directory is non-empty and recursive=False.
    """
    resolved = _validate_path(path)

    if not resolved.exists():
        raise FileNotFoundError(f"File not found: {path}")

    if resolved.is_dir():
        if not recursive:
            if any(resolved.iterdir()):
                raise OSError(f"Directory not empty: {path}. Use recursive=True.")
        import shutil
        shutil.rmtree(resolved)
    else:
        resolved.unlink()

    return DeleteFileOutput(deleted=True, path=str(resolved))


class CreateDirectoryInput(BaseModel):
    """Input for create_directory tool."""

    path: str
    parents: bool = True


class CreateDirectoryOutput(BaseModel):
    """Output for create_directory tool."""

    created: bool
    path: str


def create_directory(path: str, parents: bool = True) -> CreateDirectoryOutput:
    """
    Create a directory.

    Args:
        path: Relative or absolute path within workspace.
        parents: If True, create parent directories as needed.

    Returns:
        CreateDirectoryOutput with created status and path.

    Raises:
        OutsideWorkspaceError: If path is outside workspace.
        FileExistsError: If directory already exists and parents=False.
    """
    resolved = _validate_path(path)

    if resolved.exists():
        raise FileExistsError(f"Directory already exists: {path}")

    resolved.mkdir(parents=parents, exist_ok=True)

    return CreateDirectoryOutput(created=True, path=str(resolved))


class ListDirectoryInput(BaseModel):
    """Input for list_directory tool."""

    path: str = "."


class ListDirectoryOutput(BaseModel):
    """Output for list_directory tool."""

    entries: list[str]
    path: str


def list_directory(path: str = ".") -> ListDirectoryOutput:
    """
    List directory contents.

    Args:
        path: Relative or absolute path within workspace (default: ".").

    Returns:
        ListDirectoryOutput with entries list and path.

    Raises:
        OutsideWorkspaceError: If path is outside workspace.
        NotADirectoryError: If path is not a directory.
    """
    resolved = _validate_path(path)

    if not resolved.exists():
        raise FileNotFoundError(f"Directory not found: {path}")

    if not resolved.is_dir():
        raise NotADirectoryError(f"Path is not a directory: {path}")

    entries = [str(p.relative_to(resolved)) for p in resolved.iterdir()]

    return ListDirectoryOutput(entries=entries, path=str(resolved))


class FileExistsInput(BaseModel):
    """Input for file_exists tool."""

    path: str


class FileExistsOutput(BaseModel):
    """Output for file_exists tool."""

    exists: bool
    is_file: bool
    is_directory: bool
    path: str


def file_exists(path: str) -> FileExistsOutput:
    """
    Check if a path exists and its type.

    Args:
        path: Relative or absolute path within workspace.

    Returns:
        FileExistsOutput with exists, is_file, is_directory flags.

    Raises:
        OutsideWorkspaceError: If path is outside workspace.
    """
    resolved = _validate_path(path)

    return FileExistsOutput(
        exists=resolved.exists(),
        is_file=resolved.is_file() if resolved.exists() else False,
        is_directory=resolved.is_dir() if resolved.exists() else False,
        path=str(resolved)
    )


class GetFileHashInput(BaseModel):
    """Input for get_file_hash tool."""

    path: str


class GetFileHashOutput(BaseModel):
    """Output for get_file_hash tool."""

    hash: str
    algorithm: str
    path: str


def get_file_hash(path: str, algorithm: str = "sha256") -> GetFileHashOutput:
    """
    Compute hash of file contents.

    Args:
        path: Relative or absolute path within workspace.
        algorithm: Hash algorithm (default: sha256). Supported: md5, sha1, sha256, sha512.

    Returns:
        GetFileHashOutput with hash, algorithm, and path.

    Raises:
        OutsideWorkspaceError: If path is outside workspace.
        FileNotFoundError: If file doesn't exist.
        ValueError: If algorithm is unsupported.
    """
    supported = {"md5", "sha1", "sha256", "sha512"}
    if algorithm not in supported:
        raise ValueError(f"Unsupported hash algorithm: {algorithm}. Use one of: {supported}")

    resolved = _validate_path(path)

    if not resolved.exists():
        raise FileNotFoundError(f"File not found: {path}")

    if resolved.is_dir():
        raise IsADirectoryError(f"Path is a directory: {path}")

    hasher = hashlib.new(algorithm)
    with open(resolved, "rb") as f:
        for chunk in iter(lambda: f.read(8192), b""):
            hasher.update(chunk)

    return GetFileHashOutput(
        hash=hasher.hexdigest(),
        algorithm=algorithm,
        path=str(resolved)
    )