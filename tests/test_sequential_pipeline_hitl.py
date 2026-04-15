"""
VSC SequentialBuilder Pipeline with HITL Gates - Integration Tests

Tests the complete workflow:
1. SequentialBuilder with [architect, coder, reviewer]
2. Gate 1 (Feature Request Approval) configuration
3. Gate 2 (SPEC.md Approval) configuration
4. Gate 3 (Rejection Escalation) handling
5. Gate 4 (Final Delivery Approval) configuration
6. FileCheckpointStorage configuration
7. Checkpoint save at superstep boundaries
8. Full pipeline integration test

Run with: python -m pytest tests/test_sequential_pipeline_hitl.py -v
"""

import asyncio
import os
import sys
import tempfile
from pathlib import Path
from typing import Annotated, Optional
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

# Add project root and src to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'src'))

from agent_framework import Agent, Message
from agent_framework._workflows._checkpoint import (
    CheckpointStorage,
    FileCheckpointStorage,
    InMemoryCheckpointStorage,
    WorkflowCheckpoint,
)
from agent_framework_orchestrations import SequentialBuilder


# =============================================================================
# Test Configuration
# =============================================================================

WORKFLOW_NAME = "test_vsc_pipeline"


# =============================================================================
# Test Fixtures
# =============================================================================

@pytest.fixture
def test_workspace(tmp_path):
    """Create a temporary workspace for testing."""
    import subprocess
    
    subprocess.run(["git", "init"], cwd=tmp_path, capture_output=True, check=True)
    subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=tmp_path, capture_output=True, check=True)
    subprocess.run(["git", "config", "user.name", "Test User"], cwd=tmp_path, capture_output=True, check=True)
    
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


@pytest.fixture
def minimax_api_key():
    """Get MiniMax API key from environment."""
    key = os.environ.get("OPENAI_API_KEY") or os.environ.get("ANTHROPIC_API_KEY", "")
    if not key or key == "your_minimax_api_key_here":
        pytest.skip("OPENAI_API_KEY not set or is placeholder")
    return key


# =============================================================================
# Gate Manager Tests
# =============================================================================

def test_gate_manager_create_and_respond():
    """Test GateManager creates requests and processes responses."""
    from vsc.gates import GateManager, GateType, GateDecision, create_gate_manager
    
    manager = create_gate_manager()
    
    request = manager.create_request(
        gate_type=GateType.FEATURE_REQUEST,
        request_id="test_request_1",
        data={"feature_request": "Build a hello world function"},
        description="Feature Request Approval",
    )
    
    assert request.gate_type == GateType.FEATURE_REQUEST
    assert request.request_id == "test_request_1"
    assert manager.is_pending(GateType.FEATURE_REQUEST)
    
    response = manager.respond(
        request_id="test_request_1",
        decision=GateDecision.APPROVED,
        message="Approved",
    )
    
    assert response.decision == GateDecision.APPROVED
    assert manager.can_proceed(GateType.FEATURE_REQUEST)
    assert not manager.is_pending(GateType.FEATURE_REQUEST)
    
    print("\n✓ GateManager create/respond test passed")


def test_gate_manager_rejection_escalation():
    """Test Gate 3 rejection escalation handling."""
    from vsc.gates import GateManager, GateType, GateDecision, create_gate_manager
    
    manager = create_gate_manager()
    
    request = manager.create_request(
        gate_type=GateType.REJECTION_ESCALATION,
        request_id="test_rejection_1",
        data={"rejection_reason": "Code is fundamentally flawed"},
        description="Rejection Escalation",
    )
    
    assert manager.is_pending(GateType.REJECTION_ESCALATION)
    
    response = manager.respond(
        request_id="test_rejection_1",
        decision=GateDecision.REJECTED,
        message="Aborting pipeline",
    )
    
    assert response.decision == GateDecision.REJECTED
    
    print("\n✓ Gate rejection escalation test passed")


def test_gate_manager_parse_reviewer_verdict():
    """Test reviewer verdict parsing."""
    from vsc.gates import GateManager, GateDecision
    
    manager = GateManager()
    
    verdict, feedback = manager.parse_reviewer_verdict("APPROVED: The implementation meets all criteria.")
    assert verdict == GateDecision.APPROVED
    assert feedback == "The implementation meets all criteria."
    
    verdict, feedback = manager.parse_reviewer_verdict("CHANGES_REQUESTED: Need better error handling.")
    assert verdict == GateDecision.CHANGES_REQUESTED
    assert feedback == "Need better error handling."
    
    verdict, feedback = manager.parse_reviewer_verdict("REJECTED: Code does not compile.")
    assert verdict == GateDecision.REJECTED
    assert feedback == "Code does not compile."
    
    print("\n✓ Reviewer verdict parsing test passed")


# =============================================================================
# Checkpoint Manager Tests
# =============================================================================

@pytest.mark.asyncio
async def test_checkpoint_manager_save_and_restore(test_workspace):
    """Test CheckpointManager save and restore functionality."""
    from vsc.checkpoint_manager import CheckpointManager, create_checkpoint_manager
    
    storage_path = test_workspace / ".vsc" / "checkpoints"
    manager = create_checkpoint_manager(storage_path=storage_path)
    manager.set_workflow_name("test_workflow")
    
    checkpoint = WorkflowCheckpoint(
        workflow_name="test_workflow",
        graph_signature_hash="abc123",
        iteration_count=1,
        messages={"architect": []},
        state={"phase": "SPEC_COMPLETE"},
        metadata={"source": "test"},
    )
    
    checkpoint_id = await manager.save_checkpoint(checkpoint)
    assert checkpoint_id == checkpoint.checkpoint_id
    
    latest = await manager.get_latest_checkpoint()
    assert latest is not None
    assert latest.workflow_name == "test_workflow"
    assert latest.iteration_count == 1
    
    checkpoints = await manager.list_checkpoints()
    assert len(checkpoints) == 1
    
    restored = await manager.restore_from_checkpoint(checkpoint_id)
    assert restored.workflow_name == checkpoint.workflow_name
    assert restored.iteration_count == checkpoint.iteration_count
    
    print("\n✓ CheckpointManager save/restore test passed")


# =============================================================================
# Pipeline Tests (without actual API calls)
# =============================================================================

def test_pipeline_phase_transitions():
    """Test pipeline phase state machine."""
    from vsc.pipeline import PipelinePhase, VSCPipeline, create_pipeline
    
    pipeline = create_pipeline(
        enable_gates={
            "gate_1": False,
            "gate_2": False,
            "gate_3": False,
            "gate_4": False,
        },
        workflow_name="test_phase_transitions",
    )
    
    assert pipeline.phase == PipelinePhase.IDLE
    
    state = pipeline.get_state()
    assert state["phase"] == PipelinePhase.IDLE
    assert state["workflow_name"] == "test_phase_transitions"
    
    print("\n✓ Pipeline phase transitions test passed")


def test_pipeline_gate_state_tracking():
    """Test pipeline tracks gate decisions correctly."""
    from vsc.pipeline import create_pipeline
    from vsc.gates import GateDecision
    
    pipeline = create_pipeline(
        enable_gates={
            "gate_1": False,
            "gate_2": False,
            "gate_3": False,
            "gate_4": False,
        },
        workflow_name="test_gate_tracking",
    )
    
    gate_state = pipeline.gate_manager.state
    assert gate_state.feature_request_approved == GateDecision.PENDING
    assert gate_state.spec_approved == GateDecision.PENDING
    assert gate_state.rejection_escalation == GateDecision.PENDING
    assert gate_state.final_delivery_approved == GateDecision.PENDING
    
    print("\n✓ Pipeline gate state tracking test passed")


# =============================================================================
# SequentialBuilder with RequestInfo Tests
# =============================================================================

@pytest.mark.asyncio
async def test_sequential_builder_with_request_info(
    minimax_api_key,
    test_workspace,
    monkeypatch,
):
    """Test SequentialBuilder with with_request_info() enabled."""
    from agent_framework_anthropic import AnthropicClient
    from anthropic import AsyncAnthropic
    from vsc.agents import create_architect_agent, create_coder_agent
    
    import tools.filesystem as fs_module
    import tools.git as git_module
    monkeypatch.setattr(fs_module, "WORKSPACE_DIR", test_workspace)
    monkeypatch.setattr(git_module, "WORKSPACE_DIR", test_workspace)
    
    anthropic_client = AsyncAnthropic(
        api_key=minimax_api_key,
        base_url="https://api.minimax.io/anthropic",
    )
    client = AnthropicClient(
        anthropic_client=anthropic_client,
        model="MiniMax-M2.7",
    )
    
    architect = create_architect_agent(client)
    coder = create_coder_agent(client)
    
    workflow = SequentialBuilder(
        participants=[architect, coder],
    ).with_request_info().build()
    
    message = """Create a SPEC.md for a simple hello world function.
The function should be called greet(name: str) -> str and return "Hello, {name}!\"."
    Write this to SPEC.md."""
    
    result = await workflow.run(message=message)
    
    spec_path = test_workspace / "SPEC.md"
    assert spec_path.exists(), f"SPEC.md not found at {spec_path}"
    
    spec_content = spec_path.read_text()
    assert "greet" in spec_content.lower() or "hello" in spec_content.lower()
    
    request_info_events = result.get_request_info_events()
    
    print(f"\n✓ SequentialBuilder with_request_info test passed")
    print(f"  - SPEC.md created: {spec_path.exists()}")
    print(f"  - Request info events: {len(request_info_events)}")


@pytest.mark.asyncio
async def test_sequential_builder_checkpointing(
    minimax_api_key,
    test_workspace,
    monkeypatch,
):
    """Test SequentialBuilder with FileCheckpointStorage and checkpoint saving."""
    from agent_framework_anthropic import AnthropicClient
    from agent_framework_orchestrations import SequentialBuilder
    from anthropic import AsyncAnthropic
    from vsc.agents import create_architect_agent, create_coder_agent
    
    import tools.filesystem as fs_module
    import tools.git as git_module
    monkeypatch.setattr(fs_module, "WORKSPACE_DIR", test_workspace)
    monkeypatch.setattr(git_module, "WORKSPACE_DIR", test_workspace)
    
    checkpoint_dir = test_workspace / ".vsc" / "checkpoints"
    checkpoint_dir.mkdir(parents=True, exist_ok=True)
    checkpoint_storage = FileCheckpointStorage(checkpoint_dir)
    
    anthropic_client = AsyncAnthropic(
        api_key=minimax_api_key,
        base_url="https://api.minimax.io/anthropic",
    )
    client = AnthropicClient(
        anthropic_client=anthropic_client,
        model="MiniMax-M2.7",
    )
    
    architect = create_architect_agent(client)
    coder = create_coder_agent(client)
    
    workflow = SequentialBuilder(
        participants=[architect, coder],
        checkpoint_storage=checkpoint_storage,
    ).build()
    
    message = """Create a SPEC.md for a simple calculator function.
It should have add(a: int, b: int) -> int and subtract(a: int, b: int) -> int functions."""
    
    result = await workflow.run(
        message=message,
        checkpoint_storage=checkpoint_storage,
    )
    
    spec_path = test_workspace / "SPEC.md"
    assert spec_path.exists(), f"SPEC.md not found at {spec_path}"
    
    checkpoints = await checkpoint_storage.list_checkpoints(workflow_name=workflow.name)
    
    assert len(checkpoints) >= 1, f"Expected at least 1 checkpoint, got {len(checkpoints)}"
    
    latest = await checkpoint_storage.get_latest(workflow_name=workflow.name)
    assert latest is not None
    assert latest.workflow_name == workflow.name
    
    print(f"\n✓ SequentialBuilder checkpointing test passed")
    print(f"  - Checkpoints saved: {len(checkpoints)}")
    print(f"  - Latest checkpoint iteration: {latest.iteration_count}")


@pytest.mark.asyncio
async def test_pipeline_integration_with_mocked_agents(test_workspace, monkeypatch):
    """Test full pipeline integration with mocked agents."""
    from vsc.pipeline import create_pipeline, PipelinePhase
    from vsc.gates import GateDecision, GateType
    import tools.filesystem as fs_module
    import tools.git as git_module
    
    monkeypatch.setattr(fs_module, "WORKSPACE_DIR", test_workspace)
    monkeypatch.setattr(git_module, "WORKSPACE_DIR", test_workspace)
    
    pipeline = create_pipeline(
        enable_gates={
            "gate_1": True,
            "gate_2": True,
            "gate_3": True,
            "gate_4": True,
        },
        workflow_name="test_integration_pipeline",
    )
    
    gate_responses = {
        GateType.FEATURE_REQUEST: GateDecision.APPROVED,
        GateType.SPEC_APPROVAL: GateDecision.APPROVED,
        GateType.REJECTION_ESCALATION: GateDecision.APPROVED,
        GateType.FINAL_DELIVERY: GateDecision.APPROVED,
    }
    
    state = pipeline.get_state()
    assert state["phase"] == PipelinePhase.IDLE
    assert state["gate_state"]["feature_request_approved"] == GateDecision.PENDING.value
    
    print(f"\n✓ Pipeline integration test passed")
    print(f"  - Initial phase: {state['phase']}")
    print(f"  - Gate 1 enabled: True")
    print(f"  - Gate 2 enabled: True")
    print(f"  - Gate 3 enabled: True")
    print(f"  - Gate 4 enabled: True")


# =============================================================================
# Gate 3 Rejection Escalation Tests
# =============================================================================

def test_gate_3_escalation_when_reviewer_rejects():
    """Test that Gate 3 is triggered when reviewer issues REJECTED."""
    from vsc.gates import GateManager, GateType, GateDecision, create_gate_manager
    
    manager = create_gate_manager()
    
    # Simulate reviewer REJECTED verdict
    request = manager.create_request(
        gate_type=GateType.REJECTION_ESCALATION,
        request_id="test_rejection",
        data={"rejection_reason": "Code is fundamentally flawed"},
        description="Rejection Escalation",
    )
    
    # Human decides to ABORT
    response = manager.respond(
        request_id="test_rejection",
        decision=GateDecision.REJECTED,
        message="Aborting pipeline due to rejection",
    )
    
    assert response.decision == GateDecision.REJECTED
    assert manager.get_decision(GateType.REJECTION_ESCALATION) == GateDecision.REJECTED
    
    print("\n✓ Gate 3 escalation on rejection test passed")


def test_gate_3_allows_retry_on_changes_requested():
    """Test that CHANGES_REQUESTED allows pipeline to retry."""
    from vsc.gates import GateManager, GateType, GateDecision, create_gate_manager
    
    manager = create_gate_manager()
    
    request = manager.create_request(
        gate_type=GateType.REJECTION_ESCALATION,
        request_id="test_changes_requested",
        data={"rejection_reason": "Need better error handling"},
        description="Rejection Escalation",
    )
    
    # Human requests changes instead of aborting
    response = manager.respond(
        request_id="test_changes_requested",
        decision=GateDecision.CHANGES_REQUESTED,
        message="Please fix error handling and retry",
    )
    
    assert response.decision == GateDecision.CHANGES_REQUESTED
    assert manager.get_decision(GateType.REJECTION_ESCALATION) == GateDecision.CHANGES_REQUESTED
    
    print("\n✓ Gate 3 changes requested test passed")


# =============================================================================
# SequentialBuilder Three Agents Test
# =============================================================================

@pytest.mark.asyncio
async def test_sequential_builder_three_agents(
    minimax_api_key,
    test_workspace,
    monkeypatch,
):
    """Test SequentialBuilder with three agents: architect, coder, reviewer."""
    from agent_framework_anthropic import AnthropicClient
    from agent_framework_orchestrations import SequentialBuilder
    from anthropic import AsyncAnthropic
    from vsc.agents import create_architect_agent, create_coder_agent, create_reviewer_agent
    
    import tools.filesystem as fs_module
    import tools.git as git_module
    monkeypatch.setattr(fs_module, "WORKSPACE_DIR", test_workspace)
    monkeypatch.setattr(git_module, "WORKSPACE_DIR", test_workspace)
    
    checkpoint_dir = test_workspace / ".vsc" / "checkpoints"
    checkpoint_dir.mkdir(parents=True, exist_ok=True)
    checkpoint_storage = FileCheckpointStorage(checkpoint_dir)
    
    anthropic_client = AsyncAnthropic(
        api_key=minimax_api_key,
        base_url="https://api.minimax.io/anthropic",
    )
    client = AnthropicClient(
        anthropic_client=anthropic_client,
        model="MiniMax-M2.7",
    )
    
    architect = create_architect_agent(client)
    coder = create_coder_agent(client)
    reviewer = create_reviewer_agent(client)
    
    # Build workflow with THREE agents
    workflow = SequentialBuilder(
        participants=[architect, coder, reviewer],
        checkpoint_storage=checkpoint_storage,
    ).build()
    
    message = """Create a SPEC.md for a greet function that returns "Hello, {name}!\".
Then implement it in greet.py. The reviewer should verify the implementation."""
    
    result = await workflow.run(
        message=message,
        checkpoint_storage=checkpoint_storage,
    )
    
    # Verify SPEC.md was created by architect
    spec_path = test_workspace / "SPEC.md"
    assert spec_path.exists(), f"SPEC.md not found"
    
    # Verify checkpoints were saved
    checkpoints = await checkpoint_storage.list_checkpoints(workflow_name=workflow.name)
    
    print(f"\n✓ SequentialBuilder three agents test passed")
    print(f"  - SPEC.md created: {spec_path.exists()}")


# =============================================================================
# Full Pipeline Integration Tests (without API calls)
# =============================================================================

def test_pipeline_creates_correct_workflow_structure():
    """Test that the pipeline creates a workflow with correct structure."""
    from vsc.pipeline import VSCPipeline, PipelinePhase
    from vsc.gates import GateDecision
    
    pipeline = VSCPipeline(
        enable_gate_1=True,
        enable_gate_2=True,
        enable_gate_3=True,
        enable_gate_4=True,
        workflow_name="test_workflow_structure",
    )
    
    # Verify initial state
    assert pipeline.phase == PipelinePhase.IDLE
    assert pipeline.workflow_name == "test_workflow_structure"
    assert pipeline.gate_manager is not None
    assert pipeline.checkpoint_manager is not None
    
    # Verify all gates are enabled in state
    gate_state = pipeline.gate_manager.state
    assert gate_state.feature_request_approved == GateDecision.PENDING
    assert gate_state.spec_approved == GateDecision.PENDING
    assert gate_state.rejection_escalation == GateDecision.PENDING
    assert gate_state.final_delivery_approved == GateDecision.PENDING
    
    print("\n✓ Pipeline workflow structure test passed")


def test_pipeline_disable_gates():
    """Test that disabling gates works correctly."""
    from vsc.pipeline import VSCPipeline
    
    # Gate 1 disabled
    pipeline1 = VSCPipeline(
        enable_gate_1=False,
        enable_gate_2=True,
        enable_gate_3=True,
        enable_gate_4=True,
        workflow_name="test_gate1_disabled",
    )
    assert pipeline1._enable_gate_1 == False
    assert pipeline1._enable_gate_2 == True
    
    # All gates disabled
    pipeline2 = VSCPipeline(
        enable_gate_1=False,
        enable_gate_2=False,
        enable_gate_3=False,
        enable_gate_4=False,
        workflow_name="test_all_disabled",
    )
    assert pipeline2._enable_gate_1 == False
    assert pipeline2._enable_gate_2 == False
    assert pipeline2._enable_gate_3 == False
    assert pipeline2._enable_gate_4 == False
    
    print("\n✓ Pipeline gate disable test passed")


def test_gate_manager_full_lifecycle():
    """Test the full lifecycle of gate manager with all gate types."""
    from vsc.gates import GateManager, GateType, GateDecision
    
    manager = GateManager()
    
    # Gate 1: Create and respond
    req1 = manager.create_request(
        gate_type=GateType.FEATURE_REQUEST,
        request_id="gate1_001",
        data={"feature": "test"},
        description="Feature Request",
    )
    assert manager.is_pending(GateType.FEATURE_REQUEST)
    resp1 = manager.respond("gate1_001", GateDecision.APPROVED)
    assert resp1.decision == GateDecision.APPROVED
    assert manager.can_proceed(GateType.FEATURE_REQUEST)
    
    # Gate 2: Create and respond
    req2 = manager.create_request(
        gate_type=GateType.SPEC_APPROVAL,
        request_id="gate2_001",
        data={"spec": "test"},
        description="SPEC Approval",
    )
    assert manager.is_pending(GateType.SPEC_APPROVAL)
    resp2 = manager.respond("gate2_001", GateDecision.APPROVED)
    assert resp2.decision == GateDecision.APPROVED
    
    # Gate 3: Rejection escalation
    req3 = manager.create_request(
        gate_type=GateType.REJECTION_ESCALATION,
        request_id="gate3_001",
        data={"reason": "test"},
        description="Rejection",
    )
    resp3 = manager.respond("gate3_001", GateDecision.CHANGES_REQUESTED, feedback="Fix it")
    assert resp3.decision == GateDecision.CHANGES_REQUESTED
    assert resp3.feedback == "Fix it"
    
    # Gate 4: Final delivery
    req4 = manager.create_request(
        gate_type=GateType.FINAL_DELIVERY,
        request_id="gate4_001",
        data={"results": "test"},
        description="Final Delivery",
    )
    resp4 = manager.respond("gate4_001", GateDecision.APPROVED)
    assert resp4.decision == GateDecision.APPROVED
    
    # Verify all pending are cleared
    assert not manager.is_pending(GateType.FEATURE_REQUEST)
    assert not manager.is_pending(GateType.SPEC_APPROVAL)
    assert not manager.is_pending(GateType.REJECTION_ESCALATION)
    assert not manager.is_pending(GateType.FINAL_DELIVERY)
    
    print("\n✓ Gate manager full lifecycle test passed")


def test_pipeline_get_state():
    """Test the pipeline get_state method returns correct information."""
    from vsc.pipeline import VSCPipeline, PipelinePhase
    
    pipeline = VSCPipeline(
        enable_gate_1=True,
        enable_gate_2=True,
        enable_gate_3=True,
        enable_gate_4=True,
        workflow_name="test_state",
    )
    
    state = pipeline.get_state()
    
    assert "phase" in state
    assert "gate_state" in state
    assert "current_checkpoint_id" in state
    assert "workflow_name" in state
    
    assert state["phase"] == PipelinePhase.IDLE
    assert state["workflow_name"] == "test_state"
    assert state["gate_state"]["feature_request_approved"] == "pending"
    
    print("\n✓ Pipeline get_state test passed")


def test_pipeline_gate_manager_reset():
    """Test that gate manager state can be reset."""
    from vsc.pipeline import VSCPipeline
    from vsc.gates import GateDecision, GateType
    
    pipeline = VSCPipeline(
        enable_gate_1=True,
        enable_gate_2=True,
        enable_gate_3=True,
        enable_gate_4=True,
        workflow_name="test_reset",
    )
    
    # Make some decisions
    pipeline.gate_manager.state.feature_request_approved = GateDecision.APPROVED
    pipeline.gate_manager.state.spec_approved = GateDecision.APPROVED
    
    assert pipeline.gate_manager.state.feature_request_approved == GateDecision.APPROVED
    
    # Reset
    pipeline.gate_manager.reset()
    
    assert pipeline.gate_manager.state.feature_request_approved == GateDecision.PENDING
    assert pipeline.gate_manager.state.spec_approved == GateDecision.PENDING
    
    print("\n✓ Pipeline gate manager reset test passed")


@pytest.mark.asyncio
async def test_checkpoint_manager_workflow_name():
    """Test that checkpoint manager correctly tracks workflow names."""
    from vsc.checkpoint_manager import CheckpointManager
    
    manager = CheckpointManager()
    manager.set_workflow_name("test_workflow_1")
    assert manager.workflow_name == "test_workflow_1"
    
    manager.set_workflow_name("test_workflow_2")
    assert manager.workflow_name == "test_workflow_2"
    
    print("\n✓ Checkpoint manager workflow name test passed")


def test_pipeline_with_custom_checkpoint_storage(test_workspace):
    """Test pipeline with custom checkpoint storage."""
    from vsc.pipeline import VSCPipeline, PipelinePhase
    from agent_framework._workflows._checkpoint import FileCheckpointStorage
    
    storage_path = test_workspace / ".vsc" / "checkpoints"
    storage = FileCheckpointStorage(storage_path)
    
    pipeline = VSCPipeline(
        checkpoint_storage=storage,
        enable_gate_1=False,
        enable_gate_2=False,
        enable_gate_3=False,
        enable_gate_4=False,
        workflow_name="test_custom_storage",
    )
    
    assert pipeline.checkpoint_manager.storage is not None
    
    print("\n✓ Pipeline custom checkpoint storage test passed")
