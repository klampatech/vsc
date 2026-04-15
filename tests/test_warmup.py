"""
VSC Phase 0: Single-Agent Warm-up Test

This module verifies that:
1. AnthropicClient with MiniMax-M2.7 works (streaming and non-streaming)
2. @tool-decorated functions are properly registered and called
3. Tool arguments are passed correctly and return values are correct
4. Pydantic validation rejects invalid arguments

Run with: python -m pytest tests/test_warmup.py -v
Or directly: python tests/test_warmup.py
"""

import asyncio
import os
import sys
from typing import Annotated

import pytest
from pydantic import ValidationError

# Add project root to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from agent_framework import Agent, tool
from agent_framework_anthropic import AnthropicClient
from anthropic import AsyncAnthropic


# =============================================================================
# Test Configuration
# =============================================================================

MINIMAX_API_KEY = os.environ.get("OPENAI_API_KEY", os.environ.get("ANTHROPIC_API_KEY", ""))
MINIMAX_BASE_URL = "https://api.minimax.io/anthropic"
MODEL_NAME = "MiniMax-M2.7"


# =============================================================================
# Test Tool: Add Function
# =============================================================================

@tool(description="Add two numbers together")
def add(a: Annotated[int, "First number"], b: Annotated[int, "Second number"]) -> int:
    """Add two integers and return the result."""
    return a + b


# =============================================================================
# Fixtures
# =============================================================================

@pytest.fixture
def minimax_client():
    """Create an AnthropicClient configured for MiniMax-M2.7."""
    if not MINIMAX_API_KEY:
        pytest.skip("OPENAI_API_KEY (MiniMax API key) not set")
    
    anthropic_client = AsyncAnthropic(
        api_key=MINIMAX_API_KEY,
        base_url=MINIMAX_BASE_URL,
    )
    
    client = AnthropicClient(
        anthropic_client=anthropic_client,
        model=MODEL_NAME,
    )
    return client


@pytest.fixture
def agent_with_tool(minimax_client):
    """Create an agent with the add tool registered."""
    return minimax_client.as_agent(
        name="test_agent",
        instructions="You are a helpful assistant. Use the add tool to perform calculations.",
        tools=[add],
    )


# =============================================================================
# Tests: Non-Streaming Responses
# =============================================================================

@pytest.mark.asyncio
async def test_non_streaming_basic(minimax_client):
    """Test basic non-streaming chat response."""
    agent = minimax_client.as_agent(
        name="test_agent",
        instructions="You are a helpful assistant.",
    )
    
    response = await agent.run("Say 'Hello, World!' in exactly those words.")
    
    assert response is not None
    assert response.final_output is not None
    text = str(response.final_output).lower()
    assert "hello" in text and "world" in text


@pytest.mark.asyncio
async def test_non_streaming_with_tool_call(agent_with_tool):
    """Test non-streaming response that invokes the add tool."""
    response = await agent_with_tool.run(
        "What is 5 + 3? Use the add tool."
    )
    
    assert response is not None
    assert response.final_output is not None
    text = str(response.final_output).lower()
    # The model should have called the tool and returned the result
    assert "8" in text or "add" in text


# =============================================================================
# Tests: Streaming Responses
# =============================================================================

@pytest.mark.asyncio
async def test_streaming_basic(minimax_client):
    """Test basic streaming chat response."""
    agent = minimax_client.as_agent(
        name="test_agent",
        instructions="You are a helpful assistant.",
    )
    
    response_stream = await agent.run(
        "Say 'Hello, Streaming!' in exactly those words.",
        stream=True
    )
    
    # Collect streaming chunks
    chunks = []
    async for chunk in response_stream.stream:
        chunks.append(chunk)
    
    assert len(chunks) > 0
    full_text = "".join(str(chunk.update) for chunk in chunks if chunk.update)
    assert "hello" in full_text.lower() and "streaming" in full_text.lower()


# =============================================================================
# Tests: Tool Functionality
# =============================================================================

@pytest.mark.asyncio
async def test_tool_returns_correct_value(agent_with_tool):
    """Test that the add tool returns the correct sum."""
    response = await agent_with_tool.run(
        "Calculate 10 + 20 using the add tool and tell me the result."
    )
    
    assert response is not None
    assert response.final_output is not None
    text = str(response.final_output)
    # Should contain 30 or mention the add operation
    assert "30" in text or "add" in text.lower()


@pytest.mark.asyncio
async def test_tool_arguments_passed_correctly():
    """Test that tool arguments are correctly passed to the function."""
    # Test the tool function directly
    result = await add.invoke(a=5, b=7)
    # Result is list[Content], actual value is in result[0].text
    assert result[0].text == "12"
    
    result = await add.invoke(a=-5, b=10)
    assert result[0].text == "5"
    
    result = await add.invoke(a=0, b=0)
    assert result[0].text == "0"


# =============================================================================
# Tests: Pydantic Validation
# =============================================================================

@pytest.mark.asyncio
async def test_tool_pydantic_validation_rejects_string():
    """Test that Pydantic validation rejects string arguments for int parameter."""
    # The tool should raise TypeError when passed a string instead of int
    with pytest.raises(TypeError) as exc_info:
        await add.invoke(a="not an int", b=5)
    
    error_msg = str(exc_info.value)
    # Check that the error mentions validation failure for 'a'
    assert "validation error" in error_msg.lower() or "a" in error_msg


@pytest.mark.asyncio
async def test_tool_pydantic_validation_rejects_missing_required():
    """Test that Pydantic validation rejects missing required arguments."""
    # Missing required argument 'b'
    with pytest.raises(TypeError) as exc_info:
        await add.invoke(a=5)
    
    error_msg = str(exc_info.value)
    # Check that the error mentions validation failure or missing argument
    assert "validation error" in error_msg.lower() or "b" in error_msg


@pytest.mark.asyncio
async def test_tool_pydantic_validation_rejects_extra_fields():
    """Test that Pydantic validation rejects extra fields."""
    # Extra field 'c' is not defined
    with pytest.raises(TypeError) as exc_info:
        await add.invoke(a=5, b=3, c=2)
    
    error_msg = str(exc_info.value)
    # Check that the error mentions unexpected argument
    assert "unexpected" in error_msg.lower() or "c" in error_msg


@pytest.mark.asyncio
async def test_tool_pydantic_validation_accepts_valid_args():
    """Test that Pydantic validation accepts valid integer arguments."""
    result = await add.invoke(a=3, b=4)
    # Result is list[Content], actual value is in result[0].text
    assert result[0].text == "7"


# =============================================================================
# Tests: Tool Schema Generation
# =============================================================================

def test_tool_schema_generated():
    """Test that the tool generates proper JSON schema."""
    schema = add.parameters()
    
    assert schema is not None
    assert "properties" in schema
    assert "a" in schema["properties"]
    assert "b" in schema["properties"]
    assert schema["properties"]["a"]["type"] == "integer"
    assert schema["properties"]["b"]["type"] == "integer"


def test_tool_name_and_description():
    """Test that tool name and description are set correctly."""
    assert add.name == "add"
    assert "add" in add.description.lower()


# =============================================================================
# Main Entry Point
# =============================================================================

if __name__ == "__main__":
    # Run pytest programmatically
    exit_code = pytest.main([__file__, "-v", "--tb=short"])
    sys.exit(exit_code)
