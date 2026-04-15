"""
Greet function module.

Provides a simple greeting function that returns a personalized
greeting string in the format "Hello, {name}!".
"""


def greet(name: str) -> str:
    """Return a greeting message for the given name.

    Args:
        name: The name to greet.

    Returns:
        A greeting string in format "Hello, {name}!".

    Raises:
        ValueError: If name is empty or whitespace-only.
    """
    if not name or not name.strip():
        raise ValueError("name cannot be empty or whitespace-only")
    
    return f"Hello, {name}!"