"""
Unit Tests for Query Tools (grep, find_files)

Coverage: happy path, error conditions, edge cases, workspace boundary
enforcement. Target ≥ 90% line coverage of tools/query.py.
"""

import os
import re
import sys

import pytest

# Make project root importable
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import tools.query as query_module
from tools.query import (
    grep,
    find_files,
    GrepMatch,
    GrepOutput,
    FindFilesOutput,
)
from tools.filesystem import OutsideWorkspaceError
from vsc_config import WORKSPACE_DIR


# =============================================================================
# Fixtures
# =============================================================================


@pytest.fixture()
def ws(tmp_path, monkeypatch):
    """Isolated workspace: redirect WORKSPACE_DIR and the module-level ref."""
    monkeypatch.setattr(query_module, "WORKSPACE_DIR", tmp_path)
    # Also patch the imported name inside tools.filesystem used by _validate_path
    import tools.filesystem as fs_module
    monkeypatch.setattr(fs_module, "WORKSPACE_DIR", tmp_path)
    return tmp_path


@pytest.fixture()
def tree(ws):
    """
    Build a small directory tree inside *ws*:

        ws/
          alpha.py         — "def hello(): pass\n# TODO: fix\n"
          beta.txt         — "Hello World\nhello again\n"
          sub/
            gamma.py       — "class Foo:\n    pass\n"
            delta.md       — "# Heading\n\nSome text.\n"
          sub/deep/
            epsilon.py     — "HELLO = 1\n"
          binary.bin       — b"\x00\x01\x02" (intentional binary)
    """
    (ws / "alpha.py").write_text("def hello(): pass\n# TODO: fix\n", encoding="utf-8")
    (ws / "beta.txt").write_text("Hello World\nhello again\n", encoding="utf-8")

    sub = ws / "sub"
    sub.mkdir()
    (sub / "gamma.py").write_text("class Foo:\n    pass\n", encoding="utf-8")
    (sub / "delta.md").write_text("# Heading\n\nSome text.\n", encoding="utf-8")

    deep = sub / "deep"
    deep.mkdir()
    (deep / "epsilon.py").write_text("HELLO = 1\n", encoding="utf-8")

    (ws / "binary.bin").write_bytes(b"\x00\x01\x02")
    return ws


# =============================================================================
# grep — happy path
# =============================================================================


class TestGrepHappyPath:

    def test_single_match_in_file(self, ws, tree):
        """grep finds a pattern in a single file."""
        result = grep(pattern="TODO", path="alpha.py")
        assert isinstance(result, GrepOutput)
        assert result.match_count == 1
        assert result.matches[0].line_number == 2
        assert "TODO" in result.matches[0].line

    def test_multiple_matches_same_file(self, ws, tree):
        """Multiple lines match pattern in one file."""
        result = grep(pattern="hello", path="beta.txt", ignore_case=True)
        assert result.match_count == 2  # "Hello World" + "hello again"

    def test_recursive_search(self, ws, tree):
        """Recursive search returns matches from subdirectories."""
        result = grep(pattern="HELLO", path=".", recursive=True, ignore_case=False)
        # Only epsilon.py has "HELLO" (exact case)
        assert result.match_count == 1
        assert "epsilon.py" in result.matches[0].file

    def test_ignore_case_flag(self, ws, tree):
        """Case-insensitive search matches upper and lower."""
        result = grep(pattern="hello", path=".", ignore_case=True, recursive=True)
        # alpha.py: "hello", beta.txt: "Hello" + "hello", epsilon.py: "HELLO"
        files_hit = {m.file for m in result.matches}
        assert any("alpha.py" in f for f in files_hit)
        assert any("beta.txt" in f for f in files_hit)
        assert any("epsilon.py" in f for f in files_hit)

    def test_non_recursive_stays_in_directory(self, ws, tree):
        """Non-recursive search does not descend into sub/."""
        result = grep(pattern="class", path=".", recursive=False)
        # gamma.py is inside sub/, should not appear
        assert all("gamma" not in m.file for m in result.matches)

    def test_include_filter_restricts_file_types(self, ws, tree):
        """include='*.py' limits search to Python files."""
        result = grep(pattern="pass", path=".", include="*.py", recursive=True)
        for m in result.matches:
            assert m.file.endswith(".py")

    def test_search_single_file_directly(self, ws, tree):
        """Passing a file path directly works."""
        result = grep(pattern="class", path="sub/gamma.py")
        assert result.match_count == 1

    def test_no_matches_returns_empty(self, ws, tree):
        """Pattern with zero matches returns empty match list."""
        result = grep(pattern="ZZZNOMATCH999", path=".")
        assert result.match_count == 0
        assert result.matches == []

    def test_binary_files_skipped(self, ws, tree):
        """Files containing null bytes are silently skipped."""
        result = grep(pattern=".", path="binary.bin")
        assert result.match_count == 0
        # binary.bin was "searched" but produced zero matches because skipped
        assert result.files_searched == 0

    def test_match_contains_file_line_and_content(self, ws, tree):
        """GrepMatch includes file path, line number, and line text."""
        result = grep(pattern="def hello", path="alpha.py")
        m = result.matches[0]
        assert isinstance(m, GrepMatch)
        assert "alpha.py" in m.file
        assert m.line_number == 1
        assert "def hello" in m.line

    def test_files_searched_count(self, ws, tree):
        """files_searched reflects how many text files were inspected."""
        result = grep(pattern="ZZZNOMATCH999", path=".", recursive=True)
        # Tree has 5 text files (alpha.py, beta.txt, gamma.py, delta.md, epsilon.py)
        assert result.files_searched == 5


# =============================================================================
# grep — error handling
# =============================================================================


class TestGrepErrors:

    def test_outside_workspace_raises(self, ws):
        """Path outside workspace raises OutsideWorkspaceError."""
        outside = ws.parent / "outside_grep"
        outside.mkdir()
        (outside / "file.txt").write_text("data")
        with pytest.raises(OutsideWorkspaceError):
            grep(pattern="data", path=str(outside / "file.txt"))

    def test_path_not_found_raises(self, ws):
        """Non-existent path raises FileNotFoundError."""
        with pytest.raises(FileNotFoundError):
            grep(pattern="x", path="does_not_exist.txt")

    def test_invalid_regex_raises(self, ws, tree):
        """Invalid regex pattern propagates re.error."""
        with pytest.raises(re.error):
            grep(pattern="[unclosed", path=".")


# =============================================================================
# find_files — happy path
# =============================================================================


class TestFindFilesHappyPath:

    def test_find_python_files_recursive(self, ws, tree):
        """Find all .py files recursively."""
        result = find_files(pattern="*.py", path=".", recursive=True)
        assert isinstance(result, FindFilesOutput)
        assert result.count == 3  # alpha.py, gamma.py, epsilon.py
        for f in result.files:
            assert f.endswith(".py")

    def test_find_files_non_recursive(self, ws, tree):
        """Non-recursive only finds files directly in path."""
        result = find_files(pattern="*.py", path=".", recursive=False)
        # Only alpha.py is in the root; gamma.py/epsilon.py are in sub/
        assert result.count == 1
        assert any("alpha.py" in f for f in result.files)

    def test_find_in_subdirectory(self, ws, tree):
        """Searching a subdirectory restricts results to that subtree."""
        result = find_files(pattern="*.py", path="sub", recursive=True)
        assert result.count == 2  # gamma.py + epsilon.py
        for f in result.files:
            assert "sub" in f

    def test_find_markdown_files(self, ws, tree):
        """Find .md files."""
        result = find_files(pattern="*.md", path=".", recursive=True)
        assert result.count == 1
        assert any("delta.md" in f for f in result.files)

    def test_find_no_match_returns_empty(self, ws, tree):
        """Pattern with no matches returns empty list."""
        result = find_files(pattern="*.rs", path=".")
        assert result.count == 0
        assert result.files == []

    def test_results_are_sorted(self, ws, tree):
        """Returned file list is sorted."""
        result = find_files(pattern="*.py", path=".", recursive=True)
        assert result.files == sorted(result.files)

    def test_glob_with_double_star(self, ws, tree):
        """Explicit ** in pattern is honoured."""
        result = find_files(pattern="**/*.py", path=".", recursive=True)
        assert result.count == 3

    def test_count_matches_files_length(self, ws, tree):
        """result.count always equals len(result.files)."""
        result = find_files(pattern="*", path=".", recursive=True)
        assert result.count == len(result.files)


# =============================================================================
# find_files — error handling
# =============================================================================


class TestFindFilesErrors:

    def test_outside_workspace_raises(self, ws):
        """Path outside workspace raises OutsideWorkspaceError."""
        outside = ws.parent / "outside_find"
        outside.mkdir()
        with pytest.raises(OutsideWorkspaceError):
            find_files(pattern="*.py", path=str(outside))

    def test_nonexistent_path_raises(self, ws):
        """Non-existent directory raises FileNotFoundError."""
        with pytest.raises(FileNotFoundError):
            find_files(pattern="*.py", path="ghost_dir")

    def test_file_as_path_raises(self, ws, tree):
        """Passing a file (not dir) as path raises NotADirectoryError."""
        with pytest.raises(NotADirectoryError):
            find_files(pattern="*.py", path="alpha.py")


# =============================================================================
# Main
# =============================================================================

if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-v", "--tb=short"]))
