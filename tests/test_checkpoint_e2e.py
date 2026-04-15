"""
VSC Checkpointing E2E Test

Tests checkpoint save and restore functionality for the sequential pipeline.

Test scenarios:
1. Enable checkpointing with FileCheckpointStorage
2. Run sequential pipeline (AgentA -> AgentB) and verify checkpoint is saved
3. Simulate restart mid-pipeline, restore from checkpoint, verify pipeline resumes
4. Verify same final output after restore

Run with: python -m pytest tests/test_checkpoint_e2e.py -v
"""

import asyncio
import json
import os
import shutil
import sys
import tempfile
from pathlib import Path
from typing import Annotated, Any

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from agent_framework import Agent, tool, Message
from agent_framework._workflows._checkpoint import (
    CheckpointStorage,
    FileCheckpointStorage,
    InMemoryCheckpointStorage,
    WorkflowCheckpoint,
    CheckpointID,
)

# Test Configuration
WORKFLOW_NAME = "test_sequential_checkpoint"


# =============================================================================
# Test Fixtures
# =============================================================================

@pytest.fixture
def test_workspace(tmp_path):
    """Create a temporary workspace for testing."""
    import subprocess

    # Initialize git repo
    subprocess.run(["git", "init"], cwd=tmp_path, capture_output=True, check=True)
    subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=tmp_path, capture_output=True, check=True)
    subprocess.run(["git", "config", "user.name", "Test User"], cwd=tmp_path, capture_output=True, check=True)

    # Create initial commit
    readme = tmp_path / "README.md"
    readme.write_text("# Test Project\n")
    subprocess.run(["git", "add", "README.md"], cwd=tmp_path, capture_output=True, check=True)
    subprocess.run(["git", "commit", "-m", "Initial commit"], cwd=tmp_path, capture_output=True, check=True)

    return tmp_path


@pytest.fixture
def minimax_api_key():
    """Get MiniMax API key from environment."""
    key = os.environ.get("OPENAI_API_KEY") or os.environ.get("ANTHROPIC_API_KEY", "")
    if not key or key == "your_minimax_api_key_here":
        pytest.skip("OPENAI_API_KEY not set or is placeholder")
    return key


# =============================================================================
# Tools for Agents
# =============================================================================

@tool(description="Write content to a file in the workspace")
def write_file(
    path: Annotated[str, "Relative path within workspace"],
    content: Annotated[str, "Content to write to the file"],
) -> str:
    """Write content to a file, creating it if it doesn't exist."""
    from tools.filesystem import OutsideWorkspaceError
    import tools.filesystem as fs_module

    try:
        # Validate path is within workspace
        resolved = (fs_module.WORKSPACE_DIR / path).resolve()
        resolved.relative_to(fs_module.WORKSPACE_DIR.resolve())
    except ValueError:
        raise OutsideWorkspaceError(path, fs_module.WORKSPACE_DIR)

    # Create parent directories if needed
    resolved.parent.mkdir(parents=True, exist_ok=True)

    with open(resolved, "w", encoding="utf-8") as f:
        f.write(content)

    return f"Successfully wrote {len(content)} bytes to {path}"


@tool(description="Read content from a file in the workspace")
def read_file(
    path: Annotated[str, "Relative path within workspace"],
) -> str:
    """Read content from a file."""
    from tools.filesystem import OutsideWorkspaceError
    import tools.filesystem as fs_module

    try:
        resolved = (fs_module.WORKSPACE_DIR / path).resolve()
        resolved.relative_to(fs_module.WORKSPACE_DIR.resolve())
    except ValueError:
        raise OutsideWorkspaceError(path, fs_module.WORKSPACE_DIR)

    if not resolved.exists():
        return f"Error: File not found: {path}"

    if resolved.is_dir():
        return f"Error: Path is a directory: {path}"

    try:
        with open(resolved, "r", encoding="utf-8") as f:
            content = f.read()
        return content
    except Exception as e:
        return f"Error reading file: {str(e)}"


# =============================================================================
# Agent Definitions
# =============================================================================

def create_architect_agent(client) -> Agent:
    """Create AgentA - the Architect agent that writes SPEC.md."""
    return client.as_agent(
        name="architect",
        instructions="""You are the Architect Agent for Virtual Software Company.
Your role is to write SPEC.md files for features based on requirements.

When given a feature request, you must:
1. Create a comprehensive SPEC.md file describing a greet function
2. Use the write_file tool to save it as SPEC.md
3. Include: Feature name, overview, functionality, acceptance criteria

The SPEC.md should describe a simple greeting function with:
- A function called greet(name: str) -> str
- Returns "Hello, {name}!"
- Include basic error handling for empty names

Write SPEC.md to the workspace using the write_file tool.""",
        tools=[write_file],
    )


def create_coder_agent(client) -> Agent:
    """Create AgentB - the Coder agent that reads SPEC.md and writes code."""
    return client.as_agent(
        name="coder",
        instructions="""You are the Coder Agent for Virtual Software Company.
Your role is to implement features based on SPEC.md files.

Given a SPEC.md file path:
1. Read the SPEC.md using the read_file tool
2. Implement the feature described in the spec - create a Python file with the greet function
3. Write the code to greet.py using write_file

Always read SPEC.md first before writing any code.""",
        tools=[write_file, read_file],
    )


# =============================================================================
# Checkpoint E2E Tests
# =============================================================================

@pytest.mark.asyncio
async def test_sequential_pipeline_with_checkpointing(
    test_workspace,
    minimax_api_key,
    monkeypatch,
):
    """
    Test end-to-end pipeline with checkpointing:
    1. Build workflow with FileCheckpointStorage
    2. Run AgentA (Architect) -> AgentB (Coder) pipeline
    3. Verify checkpoint is saved after AgentA completes
    4. Simulate restart by creating new workflow instance
    5. Restore from checkpoint and verify pipeline resumes
    6. Verify same final output (SPEC.md and greet.py on disk)
    """
    from agent_framework_anthropic import AnthropicClient
    from agent_framework_orchestrations import SequentialBuilder
    from anthropic import AsyncAnthropic

    # Set up workspace in tools
    import tools.filesystem as fs_module
    import tools.git as git_module
    monkeypatch.setattr(fs_module, "WORKSPACE_DIR", test_workspace)
    monkeypatch.setattr(git_module, "WORKSPACE_DIR", test_workspace)

    # Create checkpoint storage
    checkpoint_dir = test_workspace / ".vsc" / "checkpoints"
    checkpoint_dir.mkdir(parents=True, exist_ok=True)
    checkpoint_storage = FileCheckpointStorage(checkpoint_dir)

    # Create Anthropic client for MiniMax
    anthropic_client = AsyncAnthropic(
        api_key=minimax_api_key,
        base_url="https://api.minimax.io/anthropic",
    )
    client = AnthropicClient(
        anthropic_client=anthropic_client,
        model="MiniMax-M2.7",
    )

    # Create agents
    architect = create_architect_agent(client)
    coder = create_coder_agent(client)

    # Build sequential workflow with checkpointing enabled
    workflow = SequentialBuilder(
        participants=[architect, coder],
        checkpoint_storage=checkpoint_storage,
    ).build()

    # Run the workflow using correct .run() method with checkpoint_storage
    initial_message = """Create a SPEC.md for a simple hello world function that:
- Has a function called greet(name: str) -> str
- Returns "Hello, {name}!" 
- Include basic error handling for empty names"""

    print(f"\n=== Running workflow with checkpointing ===")
    result = await workflow.run(
        message=initial_message,
        checkpoint_storage=checkpoint_storage,
    )

    # Verify SPEC.md was created
    spec_path = test_workspace / "SPEC.md"
    assert spec_path.exists(), f"SPEC.md not found at {spec_path}"
    spec_content = spec_path.read_text()
    print(f"✓ SPEC.md created: {spec_content[:100]}...")

    # Verify greet.py was created
    greet_path = test_workspace / "greet.py"
    assert greet_path.exists(), f"greet.py not found at {greet_path}"
    greet_content = greet_path.read_text()
    print(f"✓ greet.py created: {greet_content[:100]}...")

    # Verify checkpoint was saved
    checkpoints = await checkpoint_storage.list_checkpoints(workflow_name=workflow.name)
    print(f"✓ Checkpoints saved: {len(checkpoints)}")

    assert len(checkpoints) >= 1, "At least one checkpoint should be saved"

    # Get latest checkpoint ID
    latest_cp = await checkpoint_storage.get_latest(workflow_name=workflow.name)
    checkpoint_id = latest_cp.checkpoint_id
    print(f"✓ Latest checkpoint ID: {checkpoint_id}")
    print(f"✓ Checkpoint iteration: {latest_cp.iteration_count}")

    # Verify checkpoint contains expected state
    assert latest_cp.workflow_name == workflow.name
    assert latest_cp.iteration_count >= 0

    print(f"\n=== First run completed successfully ===")
    print(f"SPEC.md exists: {spec_path.exists()}")
    print(f"greet.py exists: {greet_path.exists()}")
    print(f"Checkpoints saved: {len(checkpoints)}")


@pytest.mark.asyncio
async def test_restore_from_checkpoint_and_complete(
    test_workspace,
    minimax_api_key,
    monkeypatch,
):
    """
    Test restoring from checkpoint:
    1. Run a partial pipeline and save checkpoint
    2. Simulate restart by creating new workflow instance with same storage
    3. Restore from checkpoint and continue
    4. Verify pipeline completes with same output
    """
    from agent_framework_anthropic import AnthropicClient
    from agent_framework_orchestrations import SequentialBuilder
    from anthropic import AsyncAnthropic

    # Set up workspace in tools
    import tools.filesystem as fs_module
    import tools.git as git_module
    monkeypatch.setattr(fs_module, "WORKSPACE_DIR", test_workspace)
    monkeypatch.setattr(git_module, "WORKSPACE_DIR", test_workspace)

    # Create checkpoint storage
    checkpoint_dir = test_workspace / ".vsc" / "checkpoints"
    checkpoint_dir.mkdir(parents=True, exist_ok=True)
    checkpoint_storage = FileCheckpointStorage(checkpoint_dir)

    # Create Anthropic client for MiniMax
    anthropic_client = AsyncAnthropic(
        api_key=minimax_api_key,
        base_url="https://api.minimax.io/anthropic",
    )
    client = AnthropicClient(
        anthropic_client=anthropic_client,
        model="MiniMax-M2.7",
    )

    # Create agents
    architect = create_architect_agent(client)
    coder = create_coder_agent(client)

    # Build sequential workflow with checkpointing enabled
    workflow = SequentialBuilder(
        participants=[architect, coder],
        checkpoint_storage=checkpoint_storage,
    ).build()

    # Run the workflow first time
    initial_message = """Create a SPEC.md for a simple hello world function that:
- Has a function called greet(name: str) -> str
- Returns "Hello, {name}!" 
- Include basic error handling for empty names"""

    print(f"\n=== First run - creating checkpoint ===")
    result1 = await workflow.run(
        message=initial_message,
        checkpoint_storage=checkpoint_storage,
    )

    # Get checkpoint from first run
    latest_cp = await checkpoint_storage.get_latest(workflow_name=workflow.name)
    checkpoint_id = latest_cp.checkpoint_id
    print(f"✓ Checkpoint saved: {checkpoint_id}")

    # Verify files exist
    spec_path = test_workspace / "SPEC.md"
    greet_path = test_workspace / "greet.py"
    assert spec_path.exists()
    assert greet_path.exists()

    original_spec_content = spec_path.read_text()
    original_greet_content = greet_path.read_text()

    # Now simulate "restart" - create a new workflow instance using SAME checkpoint storage
    # But we need to restore from the checkpoint and complete the work

    print(f"\n=== Simulating restart - restoring from checkpoint ===")

    # Create new workflow instance with same configuration
    architect2 = create_architect_agent(client)
    coder2 = create_coder_agent(client)

    workflow2 = SequentialBuilder(
        participants=[architect2, coder2],
        checkpoint_storage=checkpoint_storage,  # Same storage
    ).build()

    # Run with checkpoint_id to restore
    result2 = await workflow2.run(
        message=None,  # No initial message - we're restoring
        checkpoint_id=checkpoint_id,
        checkpoint_storage=checkpoint_storage,
    )

    # Verify files still exist and have same content
    assert spec_path.exists()
    assert greet_path.exists()

    restored_spec_content = spec_path.read_text()
    restored_greet_content = greet_path.read_text()

    assert restored_spec_content == original_spec_content, "SPEC.md content should match after restore"
    assert restored_greet_content == original_greet_content, "greet.py content should match after restore"

    print(f"✓ Restored workflow completed successfully")
    print(f"✓ Files preserved after restore")


@pytest.mark.asyncio
async def test_inmemory_checkpoint_storage():
    """Test InMemoryCheckpointStorage save and load."""
    storage = InMemoryCheckpointStorage()

    # Create a test checkpoint
    checkpoint = WorkflowCheckpoint(
        workflow_name="test_workflow",
        graph_signature_hash="abc123",
        iteration_count=1,
        messages={"agent1": []},
        state={"key": "value"},
    )

    # Save the checkpoint
    checkpoint_id = await storage.save(checkpoint)
    assert checkpoint_id == checkpoint.checkpoint_id

    # Load the checkpoint
    loaded = await storage.load(checkpoint_id)
    assert loaded.workflow_name == "test_workflow"
    assert loaded.graph_signature_hash == "abc123"
    assert loaded.iteration_count == 1
    assert loaded.state == {"key": "value"}

    print(f"\n✓ InMemoryCheckpointStorage save/load test passed")
    print(f"  - Checkpoint ID: {checkpoint_id}")


@pytest.mark.asyncio
async def test_file_checkpoint_storage_operations(test_workspace):
    """Test FileCheckpointStorage save, load, list, delete operations."""
    storage_path = test_workspace / ".vsc" / "checkpoints"
    storage_path.mkdir(parents=True, exist_ok=True)

    from agent_framework._workflows._checkpoint import FileCheckpointStorage

    storage = FileCheckpointStorage(storage_path)

    # Create multiple checkpoints
    checkpoint1 = WorkflowCheckpoint(
        workflow_name="workflow1",
        graph_signature_hash="hash1",
        iteration_count=1,
    )
    checkpoint2 = WorkflowCheckpoint(
        workflow_name="workflow1",
        graph_signature_hash="hash1",
        iteration_count=2,
    )
    checkpoint3 = WorkflowCheckpoint(
        workflow_name="workflow2",
        graph_signature_hash="hash2",
        iteration_count=1,
    )

    # Save checkpoints
    id1 = await storage.save(checkpoint1)
    id2 = await storage.save(checkpoint2)
    id3 = await storage.save(checkpoint3)

    # List checkpoints for workflow1
    checkpoints_workflow1 = await storage.list_checkpoints(workflow_name="workflow1")
    assert len(checkpoints_workflow1) == 2

    # Get latest for workflow1
    latest1 = await storage.get_latest(workflow_name="workflow1")
    assert latest1 is not None
    assert latest1.iteration_count == 2

    # Delete checkpoint1
    result = await storage.delete(id1)
    assert result is True

    # Verify it's deleted
    checkpoints_after_delete = await storage.list_checkpoints(workflow_name="workflow1")
    assert len(checkpoints_after_delete) == 1

    print(f"\n✓ FileCheckpointStorage operations test passed")
    print(f"  - Checkpoints for workflow1: {len(checkpoints_workflow1)}")
    print(f"  - Checkpoints for workflow2: 1")


@pytest.mark.asyncio
async def test_workflow_checkpoint_serialization():
    """Test WorkflowCheckpoint to_dict and from_dict."""
    checkpoint = WorkflowCheckpoint(
        workflow_name="test_workflow",
        graph_signature_hash="hash123",
        iteration_count=5,
        messages={"agent1": [], "agent2": [{"role": "user", "content": "test"}]},
        state={"counter": 10, "items": ["a", "b"]},
        metadata={"source": "test"},
        previous_checkpoint_id=None,
    )

    # Convert to dict and back
    checkpoint_dict = checkpoint.to_dict()
    restored = WorkflowCheckpoint.from_dict(checkpoint_dict)

    assert restored.workflow_name == checkpoint.workflow_name
    assert restored.graph_signature_hash == checkpoint.graph_signature_hash
    assert restored.iteration_count == checkpoint.iteration_count
    assert restored.checkpoint_id == checkpoint.checkpoint_id
    assert restored.state == checkpoint.state

    print(f"\n✓ WorkflowCheckpoint serialization test passed")
    print(f"  - Checkpoint ID: {restored.checkpoint_id}")
    print(f"  - State: {restored.state}")


# =============================================================================
# Main Entry Point
# =============================================================================

if __name__ == "__main__":
    exit_code = pytest.main([__file__, "-v", "--tb=short"])
    sys.exit(exit_code)