"""
VSC Phase 0: Single-Agent Warm-up (Standalone)

This is a simplified version of test_warmup.py that can be run directly
without pytest for faster iteration during development.

Usage:
    python tests/test_warmup_simple.py
"""

import asyncio
import os
import sys
from typing import Annotated

# Add project root to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from agent_framework import tool
from agent_framework_anthropic import AnthropicClient
from anthropic import AsyncAnthropic


# =============================================================================
# Configuration
# =============================================================================

MINIMAX_API_KEY = os.environ.get("OPENAI_API_KEY", os.environ.get("ANTHROPIC_API_KEY", ""))
MINIMAX_BASE_URL = "https://api.minimax.io/anthropic"
MODEL_NAME = "MiniMax-M2.7"


# =============================================================================
# Test Tool
# =============================================================================

@tool(description="Add two numbers together")
def add(a: Annotated[int, "First number"], b: Annotated[int, "Second number"]) -> int:
    """Add two integers and return the result."""
    return a + b


# =============================================================================
# Main Test Functions
# =============================================================================

async def test_basic_chat():
    """Test basic chat without tools."""
    print("\n" + "=" * 60)
    print("TEST: Basic Chat (Non-Streaming)")
    print("=" * 60)
    
    anthropic_client = AsyncAnthropic(
        api_key=MINIMAX_API_KEY,
        base_url=MINIMAX_BASE_URL,
    )
    
    client = AnthropicClient(
        anthropic_client=anthropic_client,
        model=MODEL_NAME,
    )
    
    agent = client.as_agent(
        name="test_agent",
        instructions="You are a helpful assistant.",
    )
    
    print("Sending: 'Say Hello in exactly those words'")
    response = await agent.run("Say 'Hello, World!' in exactly those words.")
    
    print(f"Response: {response.final_output}")
    assert response is not None
    assert response.final_output is not None
    
    text = str(response.final_output).lower()
    if "hello" in text and "world" in text:
        print("✓ PASSED: Basic chat works!")
        return True
    else:
        print(f"✗ FAILED: Expected 'Hello, World!' in response, got: {response.final_output}")
        return False


async def test_tool_direct():
    """Test tool invocation directly."""
    print("\n" + "=" * 60)
    print("TEST: Tool Direct Invocation")
    print("=" * 60)
    
    # Test valid arguments
    result = await add.invoke(a=5, b=7)
    # Result is list[Content], actual value is in result[0].text
    print(f"add(5, 7) = {result[0].text}")
    assert result[0].text == "12", f"Expected '12', got {result[0].text}"
    print("✓ add.invoke with valid args works!")
    
    # Test Pydantic validation rejects invalid args
    print("\nTesting Pydantic validation...")
    try:
        await add.invoke(a="not an int", b=5)
        print("✗ FAILED: Should have raised ValidationError for string argument")
        return False
    except Exception as e:
        print(f"✓ Correctly rejected invalid argument: {type(e).__name__}")
    
    try:
        await add.invoke(a=5)  # Missing required 'b'
        print("✗ FAILED: Should have raised ValidationError for missing 'b'")
        return False
    except Exception as e:
        print(f"✓ Correctly rejected missing argument: {type(e).__name__}")
    
    return True


async def test_tool_with_agent():
    """Test tool with agent."""
    print("\n" + "=" * 60)
    print("TEST: Tool with Agent")
    print("=" * 60)
    
    anthropic_client = AsyncAnthropic(
        api_key=MINIMAX_API_KEY,
        base_url=MINIMAX_BASE_URL,
    )
    
    client = AnthropicClient(
        anthropic_client=anthropic_client,
        model=MODEL_NAME,
    )
    
    agent = client.as_agent(
        name="test_agent",
        instructions="You are a helpful assistant. Use the add tool to perform calculations.",
        tools=[add],
    )
    
    print("Sending: 'What is 5 + 3? Use the add tool.'")
    response = await agent.run("What is 5 + 3? Use the add tool.")
    
    print(f"Response: {response.final_output}")
    assert response is not None
    assert response.final_output is not None
    
    text = str(response.final_output).lower()
    if "8" in text or "add" in text:
        print("✓ PASSED: Tool with agent works!")
        return True
    else:
        print(f"✗ FAILED: Expected result to mention 8 or add, got: {response.final_output}")
        return False


async def test_streaming():
    """Test streaming responses."""
    print("\n" + "=" * 60)
    print("TEST: Streaming Response")
    print("=" * 60)
    
    anthropic_client = AsyncAnthropic(
        api_key=MINIMAX_API_KEY,
        base_url=MINIMAX_BASE_URL,
    )
    
    client = AnthropicClient(
        anthropic_client=anthropic_client,
        model=MODEL_NAME,
    )
    
    agent = client.as_agent(
        name="test_agent",
        instructions="You are a helpful assistant.",
    )
    
    print("Sending: 'Say Hello in exactly those words' (streaming)")
    response_stream = await agent.run(
        "Say 'Hello, Streaming!' in exactly those words.",
        stream=True
    )
    
    chunks = []
    async for chunk in response_stream.stream:
        chunks.append(chunk)
        print(f"  Chunk: {chunk.update}", end="\r")
    
    print()  # New line after streaming
    full_text = "".join(str(chunk.update) for chunk in chunks if chunk.update)
    print(f"Full text: {full_text}")
    
    if "hello" in full_text.lower() and "streaming" in full_text.lower():
        print("✓ PASSED: Streaming works!")
        return True
    else:
        print(f"✗ FAILED: Expected 'Hello, Streaming!' in response")
        return False


def test_tool_schema():
    """Test tool schema generation."""
    print("\n" + "=" * 60)
    print("TEST: Tool Schema Generation")
    print("=" * 60)
    
    schema = add.parameters()
    print(f"Schema: {schema}")
    
    assert schema is not None
    assert "properties" in schema
    assert "a" in schema["properties"]
    assert "b" in schema["properties"]
    
    print("✓ PASSED: Tool schema generated correctly!")
    return True


# =============================================================================
# Main
# =============================================================================

async def main():
    """Run all tests."""
    if not MINIMAX_API_KEY:
        print("ERROR: OPENAI_API_KEY (MiniMax API key) not set!")
        print("Please set your MiniMax API key in the OPENAI_API_KEY environment variable.")
        sys.exit(1)
    
    print("=" * 60)
    print("VSC Phase 0: Single-Agent Warm-up")
    print("=" * 60)
    print(f"Model: {MODEL_NAME}")
    print(f"Base URL: {MINIMAX_BASE_URL}")
    
    results = []
    
    # Run tests
    results.append(("Basic Chat", await test_basic_chat()))
    results.append(("Tool Schema", test_tool_schema()))
    results.append(("Tool Direct", await test_tool_direct()))
    results.append(("Tool with Agent", await test_tool_with_agent()))
    results.append(("Streaming", await test_streaming()))
    
    # Summary
    print("\n" + "=" * 60)
    print("SUMMARY")
    print("=" * 60)
    
    all_passed = True
    for name, passed in results:
        status = "✓ PASSED" if passed else "✗ FAILED"
        print(f"  {status}: {name}")
        if not passed:
            all_passed = False
    
    if all_passed:
        print("\n✓ All tests passed!")
        return 0
    else:
        print("\n✗ Some tests failed!")
        return 1


if __name__ == "__main__":
    exit_code = asyncio.run(main())
    sys.exit(exit_code)
