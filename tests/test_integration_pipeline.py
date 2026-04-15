"""
VSC Integration Tests - Full Pipeline

Tests the complete VSC workflow:
1. Feature Request → SPEC → CODE → REVIEW
2. Checkpoint/restore functionality
3. Handoff document format validation

Run with: python -m pytest tests/test_integration_pipeline.py -v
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

from agent_framework import Agent, tool, Message
from agent_framework._workflows._checkpoint import (
    CheckpointStorage,
    FileCheckpointStorage,
    InMemoryCheckpointStorage,
    WorkflowCheckpoint,
    CheckpointID,
)
from agent_framework_orchestrations import SequentialBuilder
from agent_framework_anthropic import AnthropicClient
from agent_framework._workflows._events import WorkflowEvent

from vsc.gates import (
    GateManager,
    GateType,
    GateDecision,
    GateRequest,
    GateResponse,
    GateState,
    create_gate_manager,
)
from vsc.checkpoint_manager import CheckpointManager, create_checkpoint_manager
from vsc.pipeline import (
    VSCPipeline,
    PipelinePhase,
    create_pipeline,
    PipelineError,
    GateNotApprovedError,
)
from vsc.reviewer_logic import (
    Verdict,
    ReviewReport,
    ReviewIssue,
    verify_commit_message_format,
    verify_commit_history_format,
    determine_verdict,
    parse_test_output_for_counts,
    parse_verdict_from_message,
    write_review_report,
    check_spec_compliance,
    verify_acceptance_criteria,
    assess_code_quality,
    generate_review_summary,
    generate_review_report_content,
    generate_review_handoff_content,
)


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
def gate_manager():
    """Create a fresh GateManager for testing."""
    return create_gate_manager()


@pytest.fixture
def minimax_api_key():
    """Get MiniMax API key from environment."""
    key = os.environ.get("OPENAI_API_KEY") or os.environ.get("ANTHROPIC_API_KEY", "")
    if not key or key == "your_minimax_api_key_here":
        pytest.skip("OPENAI_API_KEY not set or is placeholder")
    return key


# =============================================================================
# Helper Tools for Agents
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
        resolved = (fs_module.WORKSPACE_DIR / path).resolve()
        resolved.relative_to(fs_module.WORKSPACE_DIR.resolve())
    except ValueError:
        raise OutsideWorkspaceError(path, fs_module.WORKSPACE_DIR)

    resolved.parent.mkdir(parents=True, exist_ok=True)
    with open(resolved, "w", encoding="utf-8") as f:
        f.write(content)

    return f"Successfully wrote {len(content)} bytes to {path}"


@tool(description="Read content from a file in the workspace")
def read_file(path: Annotated[str, "Relative path within workspace"]) -> str:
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
            return f.read()
    except Exception as e:
        return f"Error reading file: {str(e)}"


@tool(description="Get git status")
def git_status() -> str:
    """Get git status."""
    import subprocess
    import tools.git as git_module
    
    result = subprocess.run(
        ["git", "status", "--porcelain"],
        capture_output=True,
        text=True,
        cwd=str(git_module.WORKSPACE_DIR),
    )
    return result.stdout or "No changes"


@tool(description="Create a git branch")
def create_branch(branch: Annotated[str, "Branch name"]) -> str:
    """Create a git branch."""
    import subprocess
    import tools.git as git_module
    
    result = subprocess.run(
        ["git", "checkout", "-b", branch],
        capture_output=True,
        text=True,
        cwd=str(git_module.WORKSPACE_DIR),
    )
    
    if result.returncode == 0:
        return f"✓ Created and switched to branch: {branch}"
    return f"✗ Failed: {result.stderr}"


@tool(description="Commit staged changes")
def git_commit(message: Annotated[str, "Commit message"]) -> str:
    """Commit staged changes."""
    import subprocess
    import tools.git as git_module
    
    result = subprocess.run(
        ["git", "commit", "-m", message],
        capture_output=True,
        text=True,
        cwd=str(git_module.WORKSPACE_DIR),
    )
    
    if result.returncode == 0:
        return f"✓ Committed: {message}"
    return f"✗ Failed: {result.stderr}"


@tool(description="Add files to staging")
def git_add(files: Annotated[list[str], "Files to add"]) -> str:
    """Add files to git staging."""
    import subprocess
    import tools.git as git_module
    
    result = subprocess.run(
        ["git", "add"] + files,
        capture_output=True,
        text=True,
        cwd=str(git_module.WORKSPACE_DIR),
    )
    
    if result.returncode == 0:
        return f"✓ Added {len(files)} file(s)"
    return f"✗ Failed: {result.stderr}"


# =============================================================================
# Full Pipeline Integration Tests
# =============================================================================

def test_gate_manager_full_workflow():
    """Test GateManager through a complete workflow lifecycle."""
    manager = create_gate_manager()
    
    # Gate 1: Feature Request
    req1 = manager.create_request(
        gate_type=GateType.FEATURE_REQUEST,
        request_id="gate1_001",
        data={"feature": "greet function"},
        description="Feature Request Approval",
    )
    assert manager.is_pending(GateType.FEATURE_REQUEST)
    resp1 = manager.respond("gate1_001", GateDecision.APPROVED)
    assert resp1.decision == GateDecision.APPROVED
    assert manager.can_proceed(GateType.FEATURE_REQUEST)
    
    # Gate 2: SPEC Approval
    req2 = manager.create_request(
        gate_type=GateType.SPEC_APPROVAL,
        request_id="gate2_001",
        data={"spec": "greet function spec content"},
        description="SPEC.md Approval",
    )
    resp2 = manager.respond("gate2_001", GateDecision.APPROVED)
    assert resp2.decision == GateDecision.APPROVED
    
    # Gate 3: Rejection Escalation (CHANGES_REQUESTED)
    req3 = manager.create_request(
        gate_type=GateType.REJECTION_ESCALATION,
        request_id="gate3_001",
        data={"reason": "Need better error handling"},
        description="Rejection Escalation",
    )
    resp3 = manager.respond("gate3_001", GateDecision.CHANGES_REQUESTED, feedback="Add error handling")
    assert resp3.decision == GateDecision.CHANGES_REQUESTED
    assert resp3.feedback == "Add error handling"
    
    # Gate 4: Final Delivery
    req4 = manager.create_request(
        gate_type=GateType.FINAL_DELIVERY,
        request_id="gate4_001",
        data={"results": "All tests passed"},
        description="Final Delivery Approval",
    )
    
    # Check verdict BEFORE final delivery gate (which overwrites it)
    assert manager.state.last_reviewer_verdict == GateDecision.CHANGES_REQUESTED
    
    resp4 = manager.respond("gate4_001", GateDecision.APPROVED)
    assert resp4.decision == GateDecision.APPROVED
    
    # Verify all pending cleared
    assert not manager.is_pending(GateType.FEATURE_REQUEST)
    assert not manager.is_pending(GateType.SPEC_APPROVAL)
    assert not manager.is_pending(GateType.REJECTION_ESCALATION)
    assert not manager.is_pending(GateType.FINAL_DELIVERY)
    
    # After final delivery, verdict is updated to APPROVED
    assert manager.state.last_reviewer_verdict == GateDecision.APPROVED
    
    print("\n✓ GateManager full workflow test passed")


def test_pipeline_phase_state_machine():
    """Test pipeline phase transitions through complete workflow."""
    pipeline = create_pipeline(
        enable_gates={
            "gate_1": True,
            "gate_2": True,
            "gate_3": True,
            "gate_4": True,
        },
        workflow_name="test_phase_machine",
    )
    
    # Initial state
    assert pipeline.phase == PipelinePhase.IDLE
    
    # Create and approve Gate 1
    request = pipeline.gate_manager.create_request(
        gate_type=GateType.FEATURE_REQUEST,
        request_id="test_001",
        data={"feature": "test"},
        description="Feature Request",
    )
    pipeline.gate_manager.respond("test_001", GateDecision.APPROVED)
    
    # Simulate phase transitions
    pipeline._update_phase(PipelinePhase.SPEC_IN_PROGRESS)
    assert pipeline.phase == PipelinePhase.SPEC_IN_PROGRESS
    
    pipeline._update_phase(PipelinePhase.SPEC_COMPLETE)
    assert pipeline.phase == PipelinePhase.SPEC_COMPLETE
    
    pipeline._update_phase(PipelinePhase.IMPLEMENTATION_IN_PROGRESS)
    assert pipeline.phase == PipelinePhase.IMPLEMENTATION_IN_PROGRESS
    
    pipeline._update_phase(PipelinePhase.CODE_COMPLETE)
    assert pipeline.phase == PipelinePhase.CODE_COMPLETE
    
    pipeline._update_phase(PipelinePhase.REVIEW_IN_PROGRESS)
    assert pipeline.phase == PipelinePhase.REVIEW_IN_PROGRESS
    
    pipeline._update_phase(PipelinePhase.REVIEW_APPROVED)
    assert pipeline.phase == PipelinePhase.REVIEW_APPROVED
    
    pipeline._update_phase(PipelinePhase.TEST_IN_PROGRESS)
    assert pipeline.phase == PipelinePhase.TEST_IN_PROGRESS
    
    pipeline._update_phase(PipelinePhase.TEST_COMPLETE)
    assert pipeline.phase == PipelinePhase.TEST_COMPLETE
    
    pipeline._update_phase(PipelinePhase.DELIVERY_COMPLETE)
    assert pipeline.phase == PipelinePhase.DELIVERY_COMPLETE
    
    print("\n✓ Pipeline phase state machine test passed")


@pytest.mark.asyncio
async def test_checkpoint_manager_save_and_restore(test_workspace):
    """Test CheckpointManager save and restore through workflow."""
    storage_path = test_workspace / ".vsc" / "checkpoints"
    manager = create_checkpoint_manager(storage_path=storage_path)
    manager.set_workflow_name("test_save_restore")
    
    # Create and save checkpoint
    checkpoint = WorkflowCheckpoint(
        workflow_name="test_save_restore",
        graph_signature_hash="abc123",
        iteration_count=1,
        messages={"architect": [], "coder": []},
        state={"phase": PipelinePhase.SPEC_COMPLETE, "gate_state": "approved"},
        metadata={"source": "test", "feature": "greet"},
    )
    
    checkpoint_id = await manager.save_checkpoint(checkpoint)
    assert checkpoint_id == checkpoint.checkpoint_id
    
    # Retrieve latest checkpoint
    latest = await manager.get_latest_checkpoint()
    assert latest is not None
    assert latest.workflow_name == "test_save_restore"
    assert latest.iteration_count == 1
    assert latest.state["phase"] == PipelinePhase.SPEC_COMPLETE
    
    # List checkpoints
    checkpoints = await manager.list_checkpoints()
    assert len(checkpoints) == 1
    
    # Restore from checkpoint
    restored = await manager.restore_from_checkpoint(checkpoint_id)
    assert restored.workflow_name == checkpoint.workflow_name
    assert restored.graph_signature_hash == checkpoint.graph_signature_hash
    assert restored.state == checkpoint.state
    
    # Verify checkpoint history
    history = manager.get_checkpoint_history()
    assert len(history) == 1
    assert checkpoint_id in history
    
    print("\n✓ CheckpointManager save/restore test passed")


@pytest.mark.asyncio
async def test_checkpoint_manager_multiple_iterations(test_workspace):
    """Test CheckpointManager tracks multiple iterations correctly."""
    storage_path = test_workspace / ".vsc" / "checkpoints"
    manager = create_checkpoint_manager(storage_path=storage_path)
    manager.set_workflow_name("test_iterations")
    
    # Save multiple checkpoints at different iterations
    phases = [
        (PipelinePhase.SPEC_COMPLETE, 1),
        (PipelinePhase.CODE_COMPLETE, 2),
        (PipelinePhase.REVIEW_APPROVED, 3),
        (PipelinePhase.TEST_COMPLETE, 4),
        (PipelinePhase.DELIVERY_COMPLETE, 5),
    ]
    
    saved_ids = []
    for phase, iteration in phases:
        checkpoint = WorkflowCheckpoint(
            workflow_name="test_iterations",
            graph_signature_hash="hash123",
            iteration_count=iteration,
            state={"phase": phase},
        )
        cp_id = await manager.save_checkpoint(checkpoint)
        saved_ids.append(cp_id)
    
    # Verify all checkpoints saved
    assert len(manager.get_checkpoint_history()) == 5
    
    # Get latest should be the last one
    latest = await manager.get_latest_checkpoint()
    assert latest.iteration_count == 5
    assert latest.state["phase"] == PipelinePhase.DELIVERY_COMPLETE
    
    # List checkpoints should return all 5
    checkpoints = await manager.list_checkpoints()
    assert len(checkpoints) == 5
    
    # Can restore any specific checkpoint
    restored_2 = await manager.restore_from_checkpoint(saved_ids[1])
    assert restored_2.iteration_count == 2
    assert restored_2.state["phase"] == PipelinePhase.CODE_COMPLETE
    
    print("\n✓ CheckpointManager multiple iterations test passed")


# =============================================================================
# Handoff Document Format Tests
# =============================================================================

def test_spec_handoff_document_format():
    """Test SPEC.md handoff document structure and content."""
    spec_content = """# SPEC.md - Greet Function

## Feature Name
Greet Function

## Overview
A simple greeting function that returns personalized greetings.

## Functionality
- greet(name: str) -> str: Returns "Hello, {name}!"
- Handle empty names with error

## Acceptance Criteria
- [x] Function returns correct greeting
- [x] Empty name raises ValueError
- [x] Tests pass

## File Structure
- src/greet.py
- tests/test_greet.py
"""
    
    # Verify spec content has required sections
    assert "Feature Name" in spec_content or "Feature" in spec_content
    assert "Functionality" in spec_content or "function" in spec_content.lower()
    assert "Acceptance Criteria" in spec_content
    assert "greet" in spec_content.lower()
    
    print("\n✓ SPEC handoff document format test passed")


def test_code_handoff_document_format():
    """Test code handoff document structure."""
    code_handoff = {
        "phase": "IMPLEMENTATION",
        "input_artifacts": ["SPEC.md"],
        "output_artifacts": ["src/greet.py", "tests/test_greet.py"],
        "success_criteria": [
            "All tests pass",
            "Code compiles without errors",
            "Follows SPEC.md requirements"
        ],
        "commit_message": "[CODE] Implement greet function",
        "branch": "feature/greet"
    }
    
    # Verify required fields
    assert code_handoff["phase"] == "IMPLEMENTATION"
    assert "SPEC.md" in code_handoff["input_artifacts"]
    assert len(code_handoff["output_artifacts"]) > 0
    assert len(code_handoff["success_criteria"]) > 0
    assert code_handoff["commit_message"].startswith("[CODE]")
    
    print("\n✓ Code handoff document format test passed")


def test_review_handoff_document_format():
    """Test review handoff document structure."""
    report = ReviewReport(
        feature="greet function",
        verdict=Verdict.APPROVED,
        summary="Implementation meets all requirements",
        branch="feature/greet",
        commit="abc123",
        issues=[],
        recommended_actions=[],
    )
    
    handoff_content = generate_review_handoff_content(report)
    
    # Verify handoff contains required sections
    assert "Review Handoff" in handoff_content
    assert "greet function" in handoff_content
    assert "APPROVED" in handoff_content
    assert "feature/greet" in handoff_content
    assert "abc123" in handoff_content
    assert "Reviewer" in handoff_content
    assert "Routing" in handoff_content
    
    print("\n✓ Review handoff document format test passed")


def test_review_handoff_changelog_routing():
    """Test review handoff routing section for different verdicts."""
    # Test APPROVED    
    # Test APPROVED verdict
    report_approved = ReviewReport(
        feature="greet",
        verdict=Verdict.APPROVED,
        summary="Good",
        branch="main",
        commit="123",
    )
    handoff_approved = generate_review_handoff_content(report_approved)
    assert "Reviewer | Tester" in handoff_approved
    
    # Test CHANGES_REQUESTED verdict
    report_changes = ReviewReport(
        feature="greet",
        verdict=Verdict.CHANGES_REQUESTED,
        summary="Needs work",
        branch="main",
        commit="123",
    )
    handoff_changes = generate_review_handoff_content(report_changes)
    assert "Reviewer | Coder" in handoff_changes
    
    # Test REJECTED verdict
    report_rejected = ReviewReport(
        feature="greet",
        verdict=Verdict.REJECTED,
        summary="Bad",
        branch="main",
        commit="123",
    )
    handoff_rejected = generate_review_handoff_content(report_rejected)
    assert "Reviewer | Coordinator" in handoff_rejected
    
    print("\n✓ Review handoff routing test passed")


def test_review_report_format():
    """Test full review report format and structure."""
    report = ReviewReport(
        feature="greet function",
        verdict=Verdict.APPROVED,
        summary="Implementation meets all acceptance criteria and tests pass.",
        branch="feature/greet",
        commit="abc123",
        spec_compliance=[
            {"requirement": "greet function", "status": "pass", "notes": "Found"},
            {"requirement": "error handling", "status": "pass", "notes": "Found"},
        ],
        acceptance_criteria=[
            {"criterion": "Returns correct greeting", "status": "pass", "evidence": "Tests pass"},
            {"criterion": "Handles empty names", "status": "pass", "evidence": "Tests pass"},
        ],
        code_quality=[
            {"aspect": "Type hints", "status": "pass", "notes": "Found"},
            {"aspect": "Docstrings", "status": "pass", "notes": "Found"},
        ],
        issues=[
            ReviewIssue(
                severity="minor",
                category="style",
                title="Minor formatting issue",
                description="Line too long",
                location="greet.py:42",
            )
        ],
        recommended_actions=["Consider running formatter"],
    )
    
    report_content = generate_review_report_content(report)
    
    # Verify report contains all required sections
    assert "Code Review Report" in report_content
    assert "greet function" in report_content
    assert "APPROVED" in report_content
    assert "Spec Compliance" in report_content
    assert "Acceptance Criteria" in report_content
    assert "Code Quality" in report_content
    assert "Minor formatting issue" in report_content
    assert "Recommended Actions" in report_content
    assert "abc123" in report_content  # commit hash
    
    print("\n✓ Review report format test passed")


def test_test_handoff_document_format():
    """Test test handoff document structure."""
    test_handoff = """# Test Handoff

## Feature
greet function

## Test Results
- Passed: 5
- Failed: 0
- Errors: 0

## Test Coverage
- greet() with valid name: ✓
- greet() with empty name: ✓
- greet() with None: ✓

## Files
- tests/test_greet.py
- src/greet.py

## Status
TEST_COMPLETE
"""
    
    assert "Test Handoff" in test_handoff
    assert "Passed: 5" in test_handoff
    assert "TEST_COMPLETE" in test_handoff
    assert "tests/test_greet.py" in test_handoff
    
    print("\n✓ Test handoff document format test passed")


# =============================================================================
# Reviewer Logic Tests
# =============================================================================

def test_verdict_determination_approved():
    """Test verdict determination for APPROVED case."""
    spec_compliance = [
        {"status": "pass"},
        {"status": "pass"},
    ]
    test_results = (5, 0, 0)  # passed, failed, errors
    code_quality_issues = []
    critical_issues = []
    
    verdict = determine_verdict(spec_compliance, test_results, code_quality_issues, critical_issues)
    assert verdict == Verdict.APPROVED
    
    print("\n✓ Verdict determination APPROVED test passed")


def test_verdict_determination_rejected():
    """Test verdict determination for REJECTED case."""
    spec_compliance = [
        {"status": "pass"},
        {"status": "fail"},  # Failed requirement
    ]
    test_results = (3, 2, 0)  # passed, failed, errors
    code_quality_issues = []
    critical_issues = []
    
    verdict = determine_verdict(spec_compliance, test_results, code_quality_issues, critical_issues)
    assert verdict == Verdict.REJECTED
    
    print("\n✓ Verdict determination REJECTED test passed")


def test_verdict_determination_critical_issues():
    """Test verdict determination when critical issues exist."""
    spec_compliance = [
        {"status": "pass"},
    ]
    test_results = (5, 0, 0)
    code_quality_issues = [
        ReviewIssue("critical", "security", "SQL Injection", "Vulnerable query")
    ]
    critical_issues = code_quality_issues  # Same list, but we check critical explicitly
    
    verdict = determine_verdict(spec_compliance, test_results, code_quality_issues, critical_issues)
    assert verdict == Verdict.REJECTED
    
    print("\n✓ Verdict determination critical issues test passed")


def test_verdict_determination_changes_requested():
    """Test verdict determination for CHANGES_REQUESTED case."""
    spec_compliance = [
        {"status": "pass"},
    ]
    test_results = (0, 0, 0)  # No tests run
    code_quality_issues = [
        ReviewIssue("major", "style", "Line too long", "At line 42"),
        ReviewIssue("major", "style", "Missing docstring", "In greet()"),
        ReviewIssue("major", "style", "No type hints", "In greet()"),
        ReviewIssue("major", "style", "Magic numbers", "At line 10"),
    ]
    critical_issues = []
    
    verdict = determine_verdict(spec_compliance, test_results, code_quality_issues, critical_issues)
    assert verdict == Verdict.CHANGES_REQUESTED
    
    print("\n✓ Verdict determination CHANGES_REQUESTED test passed")


def test_parse_reviewer_verdict():
    """Test parsing verdicts from reviewer messages."""
    # Test APPROVED
    verdict, feedback = parse_verdict_from_message("APPROVED: All tests pass.")
    assert verdict == Verdict.APPROVED
    assert feedback == "All tests pass."
    
    # Test APPROVED without feedback
    verdict, feedback = parse_verdict_from_message("APPROVED")
    assert verdict == Verdict.APPROVED
    assert feedback is None
    
    # Test CHANGES_REQUESTED
    verdict, feedback = parse_verdict_from_message("CHANGES_REQUESTED: Need error handling.")
    assert verdict == Verdict.CHANGES_REQUESTED
    assert feedback == "Need error handling."
    
    # Test REJECTED
    verdict, feedback = parse_verdict_from_message("REJECTED: Code does not compile.")
    assert verdict == Verdict.REJECTED
    assert feedback == "Code does not compile."
    
    print("\n✓ Parse reviewer verdict test passed")


def test_parse_test_output_counts():
    """Test parsing test counts from pytest output."""
    # Format: "N passed"
    output = "5 passed"
    passed, failed, errors = parse_test_output_for_counts(output)
    assert passed == 5
    assert failed == 0
    assert errors == 0
    
    # Format: "N failed"
    output = "3 failed"
    passed, failed, errors = parse_test_output_for_counts(output)
    assert passed == 0
    assert failed == 3
    assert errors == 0
    
    # Complex output
    output = """
    ============================= test session starts ==============================
    collected 10 items
    
    tests/test_greet.py::test_greet_valid PASSED                                  [ 10%]
    tests/test_greet.py::test_greet_empty PASSED                                  [ 20%]
    tests/test_greet.py::test_greet_none FAILED                                   [ 30%]
    
    =========================== 2 passed, 1 failed in 0.05s ===========================
    """
    passed, failed, errors = parse_test_output_for_counts(output)
    assert passed == 2
    assert failed == 1
    assert errors == 0
    
    print("\n✓ Parse test output counts test passed")


def test_commit_message_format_verification():
    """Test VSC commit message format verification."""
    # Valid VSC format
    is_valid, error = verify_commit_message_format("[CODE] Add greet function", "vsc")
    assert is_valid is True
    assert error is None
    
    # Invalid - missing prefix
    is_valid, error = verify_commit_message_format("Add greet function", "vsc")
    assert is_valid is False
    assert "[CODE]" in error
    
    # Invalid - too short (must be more than just prefix)
    is_valid, error = verify_commit_message_format("[CODE] ", "vsc")
    assert is_valid is False
    
    # Invalid - line too long
    is_valid, error = verify_commit_message_format("[CODE] " + "x" * 100, "vsc")
    assert is_valid is False
    assert "72" in error
    
    print("\n✓ Commit message format verification test passed")


def test_commit_history_format_verification():
    """Test verifying commit history format."""
    log_output = """abc123 [CODE] Add greet function
def456 [CODE] Add tests
ghi789 [CODE] Fix error handling"""
    
    all_valid, invalid = verify_commit_history_format(log_output, "vsc")
    assert all_valid is True
    assert len(invalid) == 0
    
    # With one invalid
    log_output += "\njkl012 Invalid commit message"
    all_valid, invalid = verify_commit_history_format(log_output, "vsc")
    assert all_valid is False
    assert len(invalid) == 1
    
    print("\n✓ Commit history format verification test passed")


# =============================================================================
# Gate HITL Tests
# =============================================================================

def test_gate_1_feature_request_approval_flow():
    """Test Gate 1 - Feature Request Approval flow."""
    pipeline = create_pipeline(
        enable_gates={"gate_1": True, "gate_2": False, "gate_3": False, "gate_4": False},
        workflow_name="test_gate1",
    )
    
    # Initially NOT pending (no request created yet)
    assert not pipeline.gate_manager.is_pending(GateType.FEATURE_REQUEST)
    
    # Create request
    request = pipeline.gate_manager.create_request(
        gate_type=GateType.FEATURE_REQUEST,
        request_id="gate1_test",
        data={"feature": "Add greet function"},
        description="Feature Request Approval",
    )
    assert request.gate_type == GateType.FEATURE_REQUEST
    
    # Now IS pending
    assert pipeline.gate_manager.is_pending(GateType.FEATURE_REQUEST)
    
    # Initially cannot proceed
    assert not pipeline.gate_manager.can_proceed(GateType.FEATURE_REQUEST)
    
    # Approve
    pipeline.gate_manager.respond("gate1_test", GateDecision.APPROVED)
    
    # Now can proceed
    assert pipeline.gate_manager.can_proceed(GateType.FEATURE_REQUEST)
    assert pipeline.gate_manager.state.feature_request_approved == GateDecision.APPROVED
    assert not pipeline.gate_manager.is_pending(GateType.FEATURE_REQUEST)
    
    print("\n✓ Gate 1 feature request approval flow test passed")


def test_gate_2_spec_approval_flow():
    """Test Gate 2 - SPEC.md Approval flow."""
    pipeline = create_pipeline(
        enable_gates={"gate_1": False, "gate_2": True, "gate_3": False, "gate_4": False},
        workflow_name="test_gate2",
    )
    
    request = pipeline.gate_manager.create_request(
        gate_type=GateType.SPEC_APPROVAL,
        request_id="gate2_test",
        data={"spec_content": "# Greet Function\n..."},
        description="SPEC.md Approval",
    )
    
    # Approve
    response = pipeline.gate_manager.respond("gate2_test", GateDecision.APPROVED)
    assert response.decision == GateDecision.APPROVED
    assert pipeline.gate_manager.can_proceed(GateType.SPEC_APPROVAL)
    
    print("\n✓ Gate 2 spec approval flow test passed")


def test_gate_3_rejection_escalation_flow():
    """Test Gate 3 - Rejection Escalation flow with REJECTED decision."""
    pipeline = create_pipeline(
        enable_gates={"gate_1": False, "gate_2": False, "gate_3": True, "gate_4": False},
        workflow_name="test_gate3",
    )
    
    request = pipeline.gate_manager.create_request(
        gate_type=GateType.REJECTION_ESCALATION,
        request_id="gate3_reject",
        data={"rejection_reason": "Code fundamentally flawed"},
        description="Rejection Escalation",
    )
    
    # Human chooses to abort (REJECTED)
    response = pipeline.gate_manager.respond(
        "gate3_reject",
        GateDecision.REJECTED,
        message="Aborting pipeline",
    )
    assert response.decision == GateDecision.REJECTED
    
    # Cannot proceed
    assert not pipeline.gate_manager.can_proceed(GateType.REJECTION_ESCALATION)
    
    print("\n✓ Gate 3 rejection escalation flow test passed")


def test_gate_3_changes_requested_flow():
    """Test Gate 3 - Rejection Escalation flow with CHANGES_REQUESTED."""
    pipeline = create_pipeline(
        enable_gates={"gate_1": False, "gate_2": False, "gate_3": True, "gate_4": False},
        workflow_name="test_gate3_changes",
    )
    
    request = pipeline.gate_manager.create_request(
        gate_type=GateType.REJECTION_ESCALATION,
        request_id="gate3_changes",
        data={"rejection_reason": "Need error handling"},
        description="Rejection Escalation",
    )
    
    # Human requests changes
    response = pipeline.gate_manager.respond(
        "gate3_changes",
        GateDecision.CHANGES_REQUESTED,
        feedback="Please add error handling for empty names",
    )
    assert response.decision == GateDecision.CHANGES_REQUESTED
    assert response.feedback == "Please add error handling for empty names"
    
    # State should track the feedback
    assert pipeline.gate_manager.state.last_reviewer_feedback is not None
    
    print("\n✓ Gate 3 changes requested flow test passed")


def test_gate_4_final_delivery_approval_flow():
    """Test Gate 4 - Final Delivery Approval flow."""
    pipeline = create_pipeline(
        enable_gates={"gate_1": False, "gate_2": False, "gate_3": False, "gate_4": True},
        workflow_name="test_gate4",
    )
    
    request = pipeline.gate_manager.create_request(
        gate_type=GateType.FINAL_DELIVERY,
        request_id="gate4_test",
        data={"test_results": "All 10 tests passed"},
        description="Final Delivery Approval",
    )
    
    # Approve final delivery
    response = pipeline.gate_manager.respond("gate4_test", GateDecision.APPROVED)
    assert response.decision == GateDecision.APPROVED
    assert pipeline.gate_manager.can_proceed(GateType.FINAL_DELIVERY)
    
    print("\n✓ Gate 4 final delivery approval flow test passed")


def test_gate_manager_repr():
    """Test GateRequest and GateResponse repr."""
    from vsc.gates import GateRequest, GateResponse
    
    req = GateRequest(
        gate_type=GateType.FEATURE_REQUEST,
        request_id="test_001",
        data={"feature": "test"},
        description="Test request",
        timestamp="2024-01-01T00:00:00Z",
    )
    
    resp = GateResponse(
        gate_type=GateType.FEATURE_REQUEST,
        request_id="test_001",
        decision=GateDecision.APPROVED,
        message="OK",
    )
    
    assert "GateRequest" in repr(req)
    assert "test_001" in repr(req)
    assert "GateResponse" in repr(resp)
    assert "APPROVED" in repr(resp)
    
    print("\n✓ Gate repr test passed")


# =============================================================================
# Pipeline Integration Tests (without actual API calls)
# =============================================================================

def test_pipeline_with_all_gates_disabled():
    """Test pipeline with all gates disabled (for testing)."""
    pipeline = create_pipeline(
        enable_gates={"gate_1": False, "gate_2": False, "gate_3": False, "gate_4": False},
        workflow_name="test_no_gates",
    )
    
    state = pipeline.get_state()
    assert state["phase"] == PipelinePhase.IDLE
    
    assert pipeline._enable_gate_1 is False
    assert pipeline._enable_gate_2 is False
    assert pipeline._enable_gate_3 is False
    assert pipeline._enable_gate_4 is False
    
    print("\n✓ Pipeline with all gates disabled test passed")


def test_pipeline_get_state_format():
    """Test pipeline get_state returns correct format."""
    pipeline = create_pipeline(
        enable_gates={"gate_1": True, "gate_2": True, "gate_3": True, "gate_4": True},
        workflow_name="test_state_format",
    )
    
    state = pipeline.get_state()
    
    # Verify all expected keys present
    assert "phase" in state
    assert "gate_state" in state
    assert "current_checkpoint_id" in state
    assert "workflow_name" in state
    
    # Verify gate_state has all gates
    gate_state = state["gate_state"]
    assert "feature_request_approved" in gate_state
    assert "spec_approved" in gate_state
    assert "rejection_escalation" in gate_state
    assert "final_delivery_approved" in gate_state
    
    # Verify types
    assert isinstance(gate_state["feature_request_approved"], str)
    assert gate_state["feature_request_approved"] == "pending"
    
    print("\n✓ Pipeline get_state format test passed")


def test_pipeline_gate_manager_reset():
    """Test that gate manager can be reset for new runs."""
    pipeline = create_pipeline(
        enable_gates={"gate_1": True, "gate_2": True, "gate_3": True, "gate_4": True},
        workflow_name="test_reset",
    )
    
    # Make some approvals
    pipeline.gate_manager.state.feature_request_approved = GateDecision.APPROVED
    pipeline.gate_manager.state.spec_approved = GateDecision.APPROVED
    
    # Verify state changed
    assert pipeline.gate_manager.state.feature_request_approved == GateDecision.APPROVED
    
    # Reset
    pipeline.gate_manager.reset()
    
    # Verify reset
    assert pipeline.gate_manager.state.feature_request_approved == GateDecision.PENDING
    assert pipeline.gate_manager.state.spec_approved == GateDecision.PENDING
    assert len(pipeline.gate_manager.get_pending_requests()) == 0
    
    print("\n✓ Pipeline gate manager reset test passed")


def test_pipeline_error_classes():
    """Test pipeline error classes exist and are proper exceptions."""
    from vsc.pipeline import PipelineError, GateNotApprovedError, CheckpointError
    
    # PipelineError is base
    err = PipelineError("Test error")
    assert str(err) == "Test error"
    
    # GateNotApprovedError
    err = GateNotApprovedError("Gate 1 not approved")
    assert "Gate 1" in str(err)
    
    # CheckpointError
    err = CheckpointError("Checkpoint failed")
    assert "Checkpoint failed" in str(err)
    
    # Errors can be raised and caught
    try:
        raise GateNotApprovedError("Test")
    except PipelineError:
        pass  # Expected
    
    print("\n✓ Pipeline error classes test passed")


def test_create_pipeline_factory():
    """Test create_pipeline factory function."""
    pipeline = create_pipeline(
        enable_gates={"gate_1": False},
        workflow_name="test_factory",
    )
    
    assert isinstance(pipeline, VSCPipeline)
    assert pipeline.workflow_name == "test_factory"
    assert pipeline._enable_gate_1 is False
    
    print("\n✓ Create pipeline factory test passed")


# =============================================================================
# Main Entry Point
# =============================================================================

if __name__ == "__main__":
    exit_code = pytest.main([__file__, "-v", "--tb=short"])
    sys.exit(exit_code)
