"""
Unit tests for the greet function.

Tests cover:
- Valid name returns correct format
- Empty string raises ValueError
- Whitespace-only string raises ValueError
"""

import pytest
from src.greet import greet


class TestGreet:
    """Test cases for the greet function."""
    
    def test_greet_with_valid_name(self):
        """Test that greet returns correct format for valid names."""
        assert greet("World") == "Hello, World!"
        assert greet("Alice") == "Hello, Alice!"
        assert greet("Bob") == "Hello, Bob!"
    
    def test_greet_with_empty_string_raises_value_error(self):
        """Test that empty string raises ValueError."""
        with pytest.raises(ValueError):
            greet("")
    
    def test_greet_with_whitespace_only_raises_value_error(self):
        """Test that whitespace-only string raises ValueError."""
        with pytest.raises(ValueError):
            greet("   ")
        with pytest.raises(ValueError):
            greet("\t")
        with pytest.raises(ValueError):
            greet("\n")
    
    def test_greet_with_none_raises_value_error(self):
        """Test that None raises ValueError."""
        with pytest.raises(ValueError):
            greet(None)
    
    def test_greet_returns_string(self):
        """Test that greet returns a string type."""
        result = greet("Test")
        assert isinstance(result, str)
    
    def test_greet_format(self):
        """Test that return value follows 'Hello, {name}!' format."""
        name = "pytest"
        result = greet(name)
        assert result == f"Hello, {name}!"
        assert result.startswith("Hello, ")
        assert result.endswith("!")