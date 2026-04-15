# Feature Specification: greet function

## 1. Overview

**Feature Name:** greet function  
**Type:** Utility Function  
**Branch:** `feature/greet-function`  
**Commit:** 4f98ecef9d4bc6b594e1164c38d968ffbf089b2e  
**Status:** APPROVED by Reviewer, proceeding to Tester

## 2. Functionality Specification

### Core Functionality

The `greet` function returns a personalized greeting string in the format "Hello, {name}!".

### Function Signature

```python
def greet(name: str) -> str:
    """Return a greeting message for the given name.

    Args:
        name: The name to greet.

    Returns:
        A greeting string in format "Hello, {name}!".

    Raises:
        ValueError: If name is empty or whitespace-only.
    """
```

### Parameters

| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| name | str | Yes | The name to include in the greeting |

### Returns

- **Type:** str
- **Format:** "Hello, {name}!" where {name} is the input parameter

### Error Handling

- **ValueError:** Raised when `name` is:
  - An empty string ("")
  - A string containing only whitespace characters

### Edge Cases

| Input | Expected Output |
|-------|-----------------|
| "World" | "Hello, World!" |
| "Alice" | "Hello, Alice!" |
| "" (empty) | Raises ValueError |
| "   " (whitespace) | Raises ValueError |

## 3. Acceptance Criteria

- [ ] Function name is `greet`
- [ ] Parameter `name` is of type `str`
- [ ] Return type is `str`
- [ ] Return value follows "Hello, {name}!" format
- [ ] Raises `ValueError` for empty string
- [ ] Raises `ValueError` for whitespace-only string
- [ ] Type hints present on function signature
- [ ] Docstring present with Args, Returns, and Raises sections
- [ ] Unit tests exist covering:
  - Valid name returns correct format
  - Empty string raises ValueError
  - Whitespace-only string raises ValueError

## 4. File Structure

```
.
├── greet.py          # Implementation
└── test_greet.py     # Unit tests
```