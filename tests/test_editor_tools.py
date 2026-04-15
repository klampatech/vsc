"""
Unit Tests for Editor Tools (search_replace)

Coverage: happy path, regex flags, backreferences, count limiting,
error conditions, workspace boundary enforcement.
Target ≥ 90% line coverage of tools/editor.py.
"""

import os
import re
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import tools.editor as editor_module
import tools.filesystem as fs_module
from tools.editor import search_replace, SearchReplaceOutput
from tools.filesystem import OutsideWorkspaceError


# =============================================================================
# Fixtures
# =============================================================================


@pytest.fixture()
def ws(tmp_path, monkeypatch):
    """Isolated workspace pointing at tmp_path."""
    monkeypatch.setattr(editor_module, "WORKSPACE_DIR", tmp_path)
    monkeypatch.setattr(fs_module, "WORKSPACE_DIR", tmp_path)
    return tmp_path


@pytest.fixture()
def sample(ws):
    """Write a sample text file and return its relative path string."""
    path = ws / "sample.txt"
    path.write_text("Hello World\nhello world\nHELLO WORLD\n", encoding="utf-8")
    return "sample.txt"


# =============================================================================
# Happy path
# =============================================================================


class TestSearchReplaceHappyPath:

    def test_replace_all_occurrences(self, ws, sample):
        """Default (count=0) replaces every occurrence."""
        result = search_replace(
            path=sample, pattern="[Hh]ello", replacement="Hi"
        )
        assert isinstance(result, SearchReplaceOutput)
        assert result.replacements_made == 2  # "Hello" and "hello"; "HELLO" not matched
        content = (ws / sample).read_text()
        assert "Hello" not in content
        assert "hello" not in content
        assert "HELLO" in content  # unchanged — case-sensitive

    def test_replace_with_ignore_case_flag(self, ws, sample):
        """Flag 'i' makes matching case-insensitive."""
        result = search_replace(
            path=sample, pattern="hello", replacement="Hi", flags="i"
        )
        assert result.replacements_made == 3  # all three lines match
        content = (ws / sample).read_text()
        assert "Hello" not in content
        assert "hello" not in content
        assert "HELLO" not in content

    def test_replace_count_limits_substitutions(self, ws, sample):
        """count=1 replaces only the first occurrence."""
        result = search_replace(
            path=sample, pattern="hello", replacement="Hi",
            flags="i", count=1
        )
        assert result.replacements_made == 1

    def test_replace_with_backreference(self, ws):
        """Replacement can reference captured groups."""
        f = ws / "src.py"
        f.write_text("foo(bar)\nbaz(qux)\n", encoding="utf-8")
        result = search_replace(
            path="src.py", pattern=r"(\w+)\((\w+)\)", replacement=r"\2(\1)"
        )
        assert result.replacements_made == 2
        content = f.read_text()
        assert "bar(foo)" in content
        assert "qux(baz)" in content

    def test_multiline_flag(self, ws):
        """Flag 'm' makes ^ and $ match start/end of each line."""
        f = ws / "ml.txt"
        f.write_text("start: line1\nstart: line2\n", encoding="utf-8")
        result = search_replace(
            path="ml.txt", pattern=r"^start:", replacement="BEGIN:", flags="m"
        )
        assert result.replacements_made == 2

    def test_dotall_flag(self, ws):
        """Flag 's' makes . match newlines."""
        f = ws / "ds.txt"
        f.write_text("AAA\nBBB\n", encoding="utf-8")
        result = search_replace(
            path="ds.txt", pattern=r"AAA.BBB", replacement="XXX", flags="s"
        )
        assert result.replacements_made == 1
        assert "XXX" in f.read_text()

    def test_combined_flags(self, ws):
        """Multiple flag chars can be combined."""
        f = ws / "combined.txt"
        f.write_text("Foo\nfoo\n", encoding="utf-8")
        result = search_replace(
            path="combined.txt", pattern=r"foo", replacement="bar", flags="im"
        )
        assert result.replacements_made == 2

    def test_no_matches_makes_zero_replacements(self, ws, sample):
        """Zero matches leaves file unchanged and reports 0."""
        original = (ws / sample).read_text()
        result = search_replace(path=sample, pattern="ZZZNOMATCH999", replacement="X")
        assert result.replacements_made == 0
        assert (ws / sample).read_text() == original

    def test_file_is_actually_modified(self, ws):
        """Verify the file on disk contains the new content."""
        f = ws / "modify.txt"
        f.write_text("old text here\n", encoding="utf-8")
        search_replace(path="modify.txt", pattern="old", replacement="new")
        assert f.read_text() == "new text here\n"

    def test_output_path_is_absolute(self, ws, sample):
        """Returned path is an absolute string."""
        result = search_replace(path=sample, pattern="Hello", replacement="Hi")
        assert os.path.isabs(result.path)


# =============================================================================
# Error handling
# =============================================================================


class TestSearchReplaceErrors:

    def test_file_not_found_raises(self, ws):
        """FileNotFoundError for non-existent file."""
        with pytest.raises(FileNotFoundError):
            search_replace(path="ghost.txt", pattern="x", replacement="y")

    def test_is_directory_raises(self, ws):
        """IsADirectoryError when path is a directory."""
        (ws / "adir").mkdir()
        with pytest.raises(IsADirectoryError):
            search_replace(path="adir", pattern="x", replacement="y")

    def test_outside_workspace_raises(self, ws):
        """OutsideWorkspaceError for path outside workspace."""
        outside = ws.parent / "outside_sr"
        outside.mkdir()
        (outside / "file.txt").write_text("data")
        with pytest.raises(OutsideWorkspaceError):
            search_replace(
                path=str(outside / "file.txt"), pattern="data", replacement="x"
            )

    def test_invalid_regex_raises(self, ws, sample):
        """re.error for malformed regex pattern."""
        with pytest.raises(re.error):
            search_replace(path=sample, pattern="[unclosed", replacement="x")

    def test_invalid_flag_raises_value_error(self, ws, sample):
        """ValueError for unrecognised flag character."""
        with pytest.raises(ValueError, match="Unrecognised flag"):
            search_replace(path=sample, pattern="hello", replacement="hi", flags="z")

    def test_invalid_flag_in_combined_flags(self, ws, sample):
        """ValueError even when one flag in a multi-char string is bad."""
        with pytest.raises(ValueError):
            search_replace(path=sample, pattern="hello", replacement="hi", flags="ix")


# =============================================================================
# Main
# =============================================================================

if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-v", "--tb=short"]))
