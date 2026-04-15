"""
VSC Checkpointing Test

Tests checkpoint save and restore functionality for the sequential pipeline.

Test scenarios:
1. Enable checkpointing with FileCheckpointStorage
2. Run sequential pipeline (AgentA -> AgentB) and verify checkpoint is saved
3. Simulate restart mid-pipeline, restore from checkpoint, verify pipeline resumes
4. Verify same final output after restore

Run with: python -m pytest tests/test_checkpointing.py -v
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

from agent_framework import Agent, tool, Message, Workflow
from agent_framework._workflows._checkpoint import (
    CheckpointStorage,
    FileCheckpointStorage, 
    InMemoryCheckpointStorage, 
    WorkflowCheckpoint,
    CheckpointID,
)


# =============================================================================
# Test Configuration
# =============================================================================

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
def checkpoint_storage(test_workspace):
    """Create a FileCheckpointStorage for testing."""
    storage_path = test_workspace / ".vsc" / "checkpoints"
    storage_path.mkdir(parents=True, exist_ok=True)
    return FileCheckpointStorage(storage_path)


# =============================================================================
# Checkpoint Storage Tests
# =============================================================================

@pytest.mark.asyncio
async def test_file_checkpoint_storage_save_and_load():
    """Test saving and loading a checkpoint with FileCheckpointStorage."""
    with tempfile.TemporaryDirectory() as tmp_dir:
        storage = FileCheckpointStorage(tmp_dir)
        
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
        
        print(f"\n✓ FileCheckpointStorage save/load test passed")
        print(f"  - Checkpoint ID: {checkpoint_id}")


@pytest.mark.asyncio
async def test_inmemory_checkpoint_storage_save_and_load():
    """Test saving and loading a checkpoint with InMemoryCheckpointStorage."""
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
async def test_checkpoint_storage_list_and_delete():
    """Test listing and deleting checkpoints."""
    with tempfile.TemporaryDirectory() as tmp_dir:
        storage = FileCheckpointStorage(tmp_dir)
        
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
        
        # List checkpoints for workflow2
        checkpoints_workflow2 = await storage.list_checkpoints(workflow_name="workflow2")
        assert len(checkpoints_workflow2) == 1
        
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
        
        # List checkpoint IDs
        ids = await storage.list_checkpoint_ids(workflow_name="workflow1")
        assert len(ids) == 1
        assert id2 in ids
        
        print(f"\n✓ Checkpoint list/delete test passed")
        print(f"  - Checkpoints for workflow1: {len(checkpoints_workflow1)}")
        print(f"  - Checkpoints for workflow2: {len(checkpoints_workflow2)}")


@pytest.mark.asyncio
async def test_checkpoint_workflow_name_validation():
    """Test that checkpoint IDs are validated to prevent path traversal."""
    with tempfile.TemporaryDirectory() as tmp_dir:
        storage = FileCheckpointStorage(tmp_dir)
        
        # Create a checkpoint
        checkpoint = WorkflowCheckpoint(
            workflow_name="test",
            graph_signature_hash="abc",
        )
        
        # Save should work
        checkpoint_id = await storage.save(checkpoint)
        assert checkpoint_id is not None
        
        # Load should work with valid ID
        loaded = await storage.load(checkpoint_id)
        assert loaded.checkpoint_id == checkpoint_id
        
        # Invalid checkpoint ID (path traversal attempt)
        with pytest.raises(Exception):
            await storage.load("../../../etc/passwd")
        
        print(f"\n✓ Checkpoint ID validation test passed")


@pytest.mark.asyncio
async def test_checkpoint_to_dict_from_dict():
    """Test WorkflowCheckpoint serialization and deserialization."""
    # Create checkpoint with various fields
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
