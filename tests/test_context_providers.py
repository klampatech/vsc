"""
Unit Tests for Context Providers and Handoff Documents

Tests:
- ProjectContextProvider
- CompanyConventionsProvider
- DecisionLogProvider
- PhaseHandoffProvider
- ContextProviderRegistry

Golden file tests for handoff document format:
- SpecHandoff
- CodeHandoff
- ReviewHandoff
- TestHandoff
"""

import json
import os
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

import pytest

# Add project root to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from vsc.context_providers import (
    HandoffPhase,
    HandoffDocument,
    SpecHandoff,
    CodeHandoff,
    ReviewHandoff,
    TestHandoff,
    ContextProvider,
    ProjectContextProvider,
    CompanyConventionsProvider,
    DecisionLogProvider,
    PhaseHandoffProvider,
    ContextProviderRegistry,
)


# =============================================================================
# Test Fixtures
# =============================================================================

@pytest.fixture
def temp_workspace(tmp_path):
    """Create a temporary workspace directory."""
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    
    # Create GOAL.md
    (workspace / "GOAL.md").write_text("# Test Project Goal\n\nImplement a test feature.")
    
    # Create specs directory
    (workspace / "specs").mkdir()
    
    # Create src directory
    (workspace / "src").mkdir()
    
    return workspace


@pytest.fixture
def temp_memory_dir(tmp_path):
    """Create a temporary memory directory."""
    memory = tmp_path / "memory"
    memory.mkdir()
    return memory


@pytest.fixture
def temp_handoffs_dir(tmp_path):
    """Create a temporary handoffs directory."""
    handoffs = tmp_path / "handoffs"
    handoffs.mkdir()
    return handoffs


@pytest.fixture
def sample_goal_content():
    """Sample GOAL.md content."""
    return """# Virtual Software Company

## Mission
Build a simulated software company staffed entirely by AI agents.

## Goals
1. Implement automated code review
2. Create test-driven development workflow
3. Support multiple programming languages
"""


@pytest.fixture
def sample_company_md(tmp_path):
    """Create a sample company.md file."""
    company_md = tmp_path / "company.md"
    company_md.write_text("""# Coding Conventions

## Python
- Follow PEP 8
- Type hints required
- 120 char line limit

## Error Handling
- Always check errors
- Never panic
""")
    return company_md


@pytest.fixture
def sample_spec_content():
    """Sample SPEC.md content."""
    return """# Feature: User Authentication

## Overview
Implement user authentication with JWT tokens.

## Functionality
- Login endpoint
- Token generation
- Token validation

## Acceptance Criteria
1. Users can login with username/password
2. JWT tokens are returned on successful login
3. Invalid credentials return 401
"""


# =============================================================================
# Handoff Document Tests
# =============================================================================

class TestHandoffPhase:
    """Tests for HandoffPhase enum."""
    
    def test_handoff_phases_exist(self):
        """Test all expected phases are defined."""
        assert HandoffPhase.SPEC.value == "spec"
        assert HandoffPhase.IMPLEMENTATION.value == "implementation"
        assert HandoffPhase.REVIEW.value == "review"
        assert HandoffPhase.TEST.value == "test"
        assert HandoffPhase.DELIVERY.value == "delivery"
    
    def test_handoff_phase_is_string(self):
        """Test phase values are strings."""
        for phase in HandoffPhase:
            assert isinstance(phase.value, str)


class TestHandoffDocument:
    """Tests for base HandoffDocument class."""
    
    def test_create_handoff_document(self):
        """Test creating a basic handoff document."""
        handoff = HandoffDocument(
            phase=HandoffPhase.SPEC,
            from_agent="architect",
            to_agent="coder",
            timestamp="2024-01-01T00:00:00Z",
            input_artifacts=["SPEC.md"],
            output_artifacts=["src/"],
            success_criteria=["Code compiles"],
            escalation_path="On failure: notify architect",
        )
        
        assert handoff.phase == HandoffPhase.SPEC
        assert handoff.from_agent == "architect"
        assert handoff.to_agent == "coder"
        assert handoff.input_artifacts == ["SPEC.md"]
        assert handoff.output_artifacts == ["src/"]
    
    def test_handoff_to_markdown(self):
        """Test converting handoff to markdown format."""
        handoff = HandoffDocument(
            phase=HandoffPhase.SPEC,
            from_agent="architect",
            to_agent="coder",
            timestamp="2024-01-01T00:00:00Z",
            input_artifacts=["SPEC.md"],
            success_criteria=["Code compiles"],
            escalation_path="On failure: notify architect",
        )
        
        markdown = handoff.to_markdown()
        
        assert "# Handoff: SPEC" in markdown
        assert "**From:** architect" in markdown
        assert "**To:** coder" in markdown
        assert "## Input Artifacts" in markdown
        assert "- SPEC.md" in markdown
        assert "## Success Criteria" in markdown
        assert "- Code compiles" in markdown
        assert "## Escalation Path" in markdown
    
    def test_handoff_save(self, temp_handoffs_dir):
        """Test saving handoff document to file."""
        handoff = HandoffDocument(
            phase=HandoffPhase.SPEC,
            from_agent="architect",
            to_agent="coder",
            timestamp="2024-01-01T00:00:00Z",
        )
        
        # Temporarily override HANDOFFS_DIR
        import vsc.context_providers as cp
        original_dir = cp.HANDOFFS_DIR
        cp.HANDOFFS_DIR = temp_handoffs_dir
        
        try:
            saved_path = handoff.save()
            assert saved_path.exists()
            assert saved_path.name == "spec_handoff.md"
            
            content = saved_path.read_text()
            assert "# Handoff: SPEC" in content
        finally:
            cp.HANDOFFS_DIR = original_dir


class TestSpecHandoff:
    """Tests for SpecHandoff document."""
    
    def test_create_spec_handoff(self):
        """Test creating a spec handoff."""
        handoff = SpecHandoff(
            spec_path="specs/feature_spec.md",
            feature_name="User Authentication",
        )
        
        assert handoff.phase == HandoffPhase.SPEC
        assert handoff.from_agent == "architect"
        assert handoff.to_agent == "coder"
        assert handoff.spec_path == "specs/feature_spec.md"
        assert handoff.feature_name == "User Authentication"
        assert "specs/feature_spec.md" in handoff.input_artifacts
        assert "src/" in handoff.output_artifacts
    
    def test_spec_handoff_to_markdown(self, sample_spec_content):
        """Test spec handoff markdown format includes feature name and spec path."""
        handoff = SpecHandoff(
            spec_path="specs/feature_spec.md",
            feature_name="User Authentication",
        )
        
        markdown = handoff.to_markdown()
        
        assert "# SPEC HANDOFF: User Authentication" in markdown
        assert "**SPEC.md:** specs/feature_spec.md" in markdown
        assert "## Input Artifacts" in markdown
        assert "## Success Criteria" in markdown
        assert "All code files created in src/ directory" in handoff.success_criteria


class TestCodeHandoff:
    """Tests for CodeHandoff document."""
    
    def test_create_code_handoff(self):
        """Test creating a code handoff."""
        handoff = CodeHandoff(
            spec_path="SPEC.md",
            code_files=["src/auth.py", "src/token.py"],
            test_files=["tests/test_auth.py"],
        )
        
        assert handoff.phase == HandoffPhase.IMPLEMENTATION
        assert handoff.from_agent == "coder"
        assert handoff.to_agent == "reviewer"
        assert handoff.spec_path == "SPEC.md"
        assert handoff.code_files == ["src/auth.py", "src/token.py"]
        assert handoff.test_files == ["tests/test_auth.py"]
    
    def test_code_handoff_to_markdown(self):
        """Test code handoff markdown format includes code and test files."""
        handoff = CodeHandoff(
            spec_path="SPEC.md",
            code_files=["src/auth.py", "src/token.py"],
            test_files=["tests/test_auth.py"],
        )
        
        markdown = handoff.to_markdown()
        
        assert "# CODE HANDOFF" in markdown
        assert "**SPEC.md:** SPEC.md" in markdown
        assert "**Code Files:**" in markdown
        assert "- src/auth.py" in markdown
        assert "- src/token.py" in markdown
        assert "**Test Files:**" in markdown
        assert "- tests/test_auth.py" in markdown


class TestReviewHandoff:
    """Tests for ReviewHandoff document."""
    
    def test_review_handoff_approved(self):
        """Test creating a review handoff with APPROVED verdict."""
        handoff = ReviewHandoff(
            verdict="APPROVED",
            feedback="Code meets all requirements.",
            spec_path="SPEC.md",
            code_files=["src/auth.py"],
        )
        
        assert handoff.phase == HandoffPhase.REVIEW
        assert handoff.verdict == "APPROVED"
        assert handoff.to_agent == "coder"
    
    def test_review_handoff_rejected(self):
        """Test creating a review handoff with REJECTED verdict."""
        handoff = ReviewHandoff(
            verdict="REJECTED",
            feedback="Security vulnerability found.",
            spec_path="SPEC.md",
            code_files=["src/auth.py"],
        )
        
        assert handoff.verdict == "REJECTED"
        assert handoff.to_agent == "coordinator"
    
    def test_review_handoff_changes_requested(self):
        """Test creating a review handoff with CHANGES_REQUESTED verdict."""
        handoff = ReviewHandoff(
            verdict="CHANGES_REQUESTED",
            feedback="Please add error handling.",
            spec_path="SPEC.md",
            code_files=["src/auth.py"],
            changes_requested=["Add try/catch blocks", "Log errors"],
        )
        
        assert handoff.verdict == "CHANGES_REQUESTED"
        assert handoff.to_agent == "coder"
        assert "Add try/catch blocks" in handoff.changes_requested


class TestTestHandoff:
    """Tests for TestHandoff document."""
    
    def test_test_handoff_pass(self):
        """Test creating a test handoff with passing tests."""
        handoff = TestHandoff(
            spec_path="SPEC.md",
            test_results="10 passed, 0 failed",
            test_files=["tests/test_auth.py"],
            all_passed=True,
        )
        
        assert handoff.phase == HandoffPhase.TEST
        assert handoff.from_agent == "tester"
        assert handoff.to_agent == "coordinator"
        assert handoff.all_passed is True
    
    def test_test_handoff_fail(self):
        """Test creating a test handoff with failing tests."""
        handoff = TestHandoff(
            spec_path="SPEC.md",
            test_results="8 passed, 2 failed",
            test_files=["tests/test_auth.py"],
            all_passed=False,
        )
        
        assert handoff.all_passed is False
    
    def test_test_handoff_to_markdown(self):
        """Test test handoff markdown format includes results."""
        handoff = TestHandoff(
            spec_path="SPEC.md",
            test_results="10 passed, 0 failed",
            test_files=["tests/test_auth.py"],
            all_passed=True,
        )
        
        markdown = handoff.to_markdown()
        
        assert "# TEST HANDOFF" in markdown
        assert "**Result:** PASS" in markdown
        assert "10 passed, 0 failed" in markdown


# =============================================================================
# ProjectContextProvider Tests
# =============================================================================

class TestProjectContextProvider:
    """Tests for ProjectContextProvider."""
    
    def test_init_default(self):
        """Test initialization with defaults."""
        provider = ProjectContextProvider()
        
        assert provider._phase == "IDLE"
        assert provider._workspace_dir.name == "vsc"
    
    def test_init_custom(self, temp_workspace):
        """Test initialization with custom workspace."""
        provider = ProjectContextProvider(
            workspace_dir=temp_workspace,
            phase="SPEC_IN_PROGRESS",
        )
        
        assert provider._workspace_dir == temp_workspace
        assert provider._phase == "SPEC_IN_PROGRESS"
    
    def test_set_phase(self, temp_workspace):
        """Test setting the pipeline phase."""
        provider = ProjectContextProvider(workspace_dir=temp_workspace)
        
        provider.set_phase("IMPLEMENTATION_IN_PROGRESS")
        
        assert provider._phase == "IMPLEMENTATION_IN_PROGRESS"
    
    def test_set_active_spec(self, temp_workspace, sample_spec_content):
        """Test setting the active spec path and loading content."""
        spec_path = temp_workspace / "specs" / "feature.md"
        spec_path.write_text(sample_spec_content)
        
        provider = ProjectContextProvider(workspace_dir=temp_workspace)
        provider.set_active_spec("specs/feature.md")
        
        assert provider._active_spec_path == "specs/feature.md"
        assert "User Authentication" in provider._spec_content
    
    def test_get_context_no_goal(self, temp_workspace):
        """Test get_context when GOAL.md doesn't exist."""
        (temp_workspace / "GOAL.md").unlink()
        
        provider = ProjectContextProvider(workspace_dir=temp_workspace)
        context = provider.get_context()
        
        assert "## PROJECT CONTEXT" in context
        assert "**Current Phase:** IDLE" in context
        assert "No GOAL.md found" in context
    
    def test_get_context_with_goal(self, temp_workspace, sample_goal_content):
        """Test get_context with GOAL.md content."""
        (temp_workspace / "GOAL.md").write_text(sample_goal_content)
        
        provider = ProjectContextProvider(workspace_dir=temp_workspace)
        context = provider.get_context()
        
        assert "## PROJECT CONTEXT" in context
        assert "**Current Phase:** IDLE" in context
        assert "### Project Goal" in context
        assert "Virtual Software Company" in context
    
    def test_get_context_with_spec(self, temp_workspace, sample_goal_content, sample_spec_content):
        """Test get_context includes active spec content."""
        (temp_workspace / "GOAL.md").write_text(sample_goal_content)
        spec_path = temp_workspace / "SPEC.md"
        spec_path.write_text(sample_spec_content)
        
        provider = ProjectContextProvider(workspace_dir=temp_workspace)
        provider.set_active_spec("SPEC.md")
        
        context = provider.get_context()
        
        assert "### Active Spec (SPEC.md)" in context
        assert "User Authentication" in context
    
    def test_refresh(self, temp_workspace, sample_goal_content):
        """Test refresh reloads content from disk."""
        (temp_workspace / "GOAL.md").write_text(sample_goal_content)
        
        provider = ProjectContextProvider(workspace_dir=temp_workspace)
        provider.get_context()  # Load content
        
        # Modify the file
        (temp_workspace / "GOAL.md").write_text("Updated goal content")
        
        provider.refresh()
        context = provider.get_context()
        
        assert "Updated goal content" in context


# =============================================================================
# CompanyConventionsProvider Tests
# =============================================================================

class TestCompanyConventionsProvider:
    """Tests for CompanyConventionsProvider."""
    
    def test_init_default(self):
        """Test initialization with defaults."""
        provider = CompanyConventionsProvider()
        
        assert provider._company_md_path.name == "company.md"
    
    def test_init_custom(self, sample_company_md):
        """Test initialization with custom path."""
        provider = CompanyConventionsProvider(
            company_md_path=sample_company_md,
        )
        
        assert provider._company_md_path == sample_company_md
    
    def test_get_context_with_file(self, sample_company_md):
        """Test get_context loads company conventions."""
        provider = CompanyConventionsProvider(
            company_md_path=sample_company_md,
        )
        
        context = provider.get_context()
        
        assert "## COMPANY CONVENTIONS" in context
        assert "# Coding Conventions" in context
        assert "Follow PEP 8" in context
    
    def test_get_context_without_file(self, tmp_path):
        """Test get_context when file doesn't exist."""
        provider = CompanyConventionsProvider(
            company_md_path=tmp_path / "nonexistent.md",
        )
        
        context = provider.get_context()
        
        assert "## COMPANY CONVENTIONS" in context
        assert "not found" in context
    
    def test_refresh(self, sample_company_md):
        """Test refresh reloads conventions."""
        provider = CompanyConventionsProvider(
            company_md_path=sample_company_md,
        )
        provider.get_context()  # Load content
        
        # Modify the file
        sample_company_md.write_text("# Updated Conventions\n\nNew content.")
        
        provider.refresh()
        context = provider.get_context()
        
        assert "Updated Conventions" in context


# =============================================================================
# DecisionLogProvider Tests
# =============================================================================

class TestDecisionLogProvider:
    """Tests for DecisionLogProvider."""
    
    def test_init_default(self, temp_memory_dir):
        """Test initialization with defaults."""
        provider = DecisionLogProvider()
        
        assert provider._decisions == []
    
    def test_init_custom_memory_dir(self, temp_memory_dir):
        """Test initialization with custom memory directory."""
        provider = DecisionLogProvider(memory_dir=temp_memory_dir)
        
        assert provider._memory_dir == temp_memory_dir
        assert provider._decisions_file == temp_memory_dir / "decisions.json"
    
    def test_add_decision(self, temp_memory_dir):
        """Test adding a decision."""
        provider = DecisionLogProvider(memory_dir=temp_memory_dir)
        
        provider.add_decision(
            decision="Use JWT for authentication",
            rationale="Industry standard, stateless",
            decided_by="architect",
            approved_by="human_operator",
        )
        
        assert len(provider._decisions) == 1
        assert provider._decisions[0]["decision"] == "Use JWT for authentication"
        assert provider._decisions[0]["decided_by"] == "architect"
        assert provider._decisions[0]["approved_by"] == "human_operator"
        assert "id" in provider._decisions[0]
        assert "timestamp" in provider._decisions[0]
    
    def test_add_decision_saves_to_file(self, temp_memory_dir):
        """Test adding a decision persists to file."""
        provider = DecisionLogProvider(memory_dir=temp_memory_dir)
        
        provider.add_decision(
            decision="Use JWT for authentication",
            rationale="Industry standard, stateless",
            decided_by="architect",
        )
        
        assert provider._decisions_file.exists()
        
        # Create new provider to verify persistence
        provider2 = DecisionLogProvider(memory_dir=temp_memory_dir)
        provider2._load_decisions()
        
        assert len(provider2._decisions) == 1
        assert provider2._decisions[0]["decision"] == "Use JWT for authentication"
    
    def test_get_recent_decisions(self, temp_memory_dir):
        """Test getting recent decisions."""
        provider = DecisionLogProvider(memory_dir=temp_memory_dir)
        
        # Add multiple decisions
        for i in range(15):
            provider.add_decision(
                decision=f"Decision {i}",
                rationale=f"Reason {i}",
                decided_by="architect",
            )
        
        recent = provider.get_recent_decisions(limit=5)
        
        assert len(recent) == 5
        assert recent[-1]["decision"] == "Decision 14"
    
    def test_get_context_no_decisions(self, temp_memory_dir):
        """Test get_context when no decisions exist."""
        provider = DecisionLogProvider(memory_dir=temp_memory_dir)
        
        context = provider.get_context()
        
        assert "## ARCHITECTURAL DECISIONS" in context
        assert "No architectural decisions recorded yet" in context
    
    def test_get_context_with_decisions(self, temp_memory_dir):
        """Test get_context includes decision content."""
        provider = DecisionLogProvider(memory_dir=temp_memory_dir)
        
        provider.add_decision(
            decision="Use JWT for authentication",
            rationale="Industry standard",
            decided_by="architect",
            approved_by="human",
        )
        
        context = provider.get_context()
        
        assert "## ARCHITECTURAL DECISIONS" in context
        assert "Use JWT for authentication" in context
        assert "Industry standard" in context
    
    def test_refresh(self, temp_memory_dir):
        """Test refresh reloads decisions from file."""
        provider = DecisionLogProvider(memory_dir=temp_memory_dir)
        
        provider.add_decision(
            decision="Original decision",
            rationale="Original reason",
            decided_by="architect",
        )
        
        # Modify the file directly
        import json
        with open(provider._decisions_file, "w") as f:
            json.dump([{
                "id": "modified",
                "timestamp": "2024-01-01T00:00:00Z",
                "decision": "Modified decision",
                "rationale": "Modified reason",
                "decided_by": "architect",
            }], f)
        
        provider.refresh()
        
        assert len(provider._decisions) == 1
        assert provider._decisions[0]["decision"] == "Modified decision"


# =============================================================================
# PhaseHandoffProvider Tests
# =============================================================================

class TestPhaseHandoffProvider:
    """Tests for PhaseHandoffProvider."""
    
    def test_init_default(self):
        """Test initialization with defaults."""
        provider = PhaseHandoffProvider()
        
        assert provider._handoffs_dir.name == "handoffs"
        assert provider._current_handoff is None
    
    def test_init_custom(self, temp_handoffs_dir):
        """Test initialization with custom handoffs directory."""
        provider = PhaseHandoffProvider(handoffs_dir=temp_handoffs_dir)
        
        assert provider._handoffs_dir == temp_handoffs_dir
    
    def test_set_handoff(self, temp_handoffs_dir):
        """Test setting the current handoff."""
        provider = PhaseHandoffProvider(handoffs_dir=temp_handoffs_dir)
        
        handoff = SpecHandoff(
            spec_path="SPEC.md",
            feature_name="Test Feature",
        )
        
        provider.set_handoff(handoff)
        
        assert provider._current_handoff == handoff
        assert "Test Feature" in provider._handoff_content
    
    def test_get_latest_handoff_no_files(self, temp_handoffs_dir):
        """Test get_latest_handoff when no files exist."""
        provider = PhaseHandoffProvider(handoffs_dir=temp_handoffs_dir)
        
        latest = provider.get_latest_handoff()
        
        assert latest is None
    
    def test_get_latest_handoff_with_files(self, temp_handoffs_dir):
        """Test get_latest_handoff returns most recent file."""
        # Create multiple handoff files
        (temp_handoffs_dir / "old_handoff.md").write_text("# Old Handoff")
        (temp_handoffs_dir / "new_handoff.md").write_text("# New Handoff")
        
        # Make new_handoff.md more recent
        import time
        time.sleep(0.1)
        (temp_handoffs_dir / "new_handoff.md").touch()
        
        provider = PhaseHandoffProvider(handoffs_dir=temp_handoffs_dir)
        latest = provider.get_latest_handoff()
        
        assert latest is not None
        assert "# New Handoff" in latest
    
    def test_get_context_with_current_handoff(self, temp_handoffs_dir):
        """Test get_context includes current handoff content."""
        provider = PhaseHandoffProvider(handoffs_dir=temp_handoffs_dir)
        
        handoff = SpecHandoff(
            spec_path="SPEC.md",
            feature_name="Test Feature",
        )
        provider.set_handoff(handoff)
        
        context = provider.get_context()
        
        assert "## PREVIOUS PHASE HANDOFF" in context
        assert "Test Feature" in context
    
    def test_get_context_without_handoff(self, temp_handoffs_dir):
        """Test get_context when no handoff is set."""
        provider = PhaseHandoffProvider(handoffs_dir=temp_handoffs_dir)
        
        context = provider.get_context()
        
        assert "## PREVIOUS PHASE HANDOFF" in context
        assert "No previous handoff found" in context
    
    def test_refresh(self, temp_handoffs_dir):
        """Test refresh reloads from disk."""
        provider = PhaseHandoffProvider(handoffs_dir=temp_handoffs_dir)
        
        # Create a handoff file
        (temp_handoffs_dir / "spec_handoff.md").write_text("# SPEC HANDOFF\n\nContent")
        provider._handoff_content = "Old content"
        
        provider.refresh()
        
        assert "SPEC HANDOFF" in provider._handoff_content


# =============================================================================
# ContextProviderRegistry Tests
# =============================================================================

class TestContextProviderRegistry:
    """Tests for ContextProviderRegistry."""
    
    def test_init(self):
        """Test initialization."""
        registry = ContextProviderRegistry()
        
        assert registry._providers == {}
    
    def test_register(self, temp_workspace):
        """Test registering a context provider."""
        registry = ContextProviderRegistry()
        provider = ProjectContextProvider(workspace_dir=temp_workspace)
        
        registry.register("project", provider)
        
        assert "project" in registry._providers
        assert registry.get("project") == provider
    
    def test_get_registered(self):
        """Test getting a registered provider."""
        registry = ContextProviderRegistry()
        provider = ProjectContextProvider()
        
        registry.register("project", provider)
        
        assert registry.get("project") == provider
    
    def test_get_not_registered(self):
        """Test getting a non-registered provider returns None."""
        registry = ContextProviderRegistry()
        
        assert registry.get("nonexistent") is None
    
    def test_get_all_context(self, temp_workspace, sample_company_md, temp_memory_dir):
        """Test getting combined context from all providers."""
        registry = ContextProviderRegistry()
        
        # Register providers
        registry.register("project", ProjectContextProvider(workspace_dir=temp_workspace))
        registry.register("company", CompanyConventionsProvider(company_md_path=sample_company_md))
        registry.register("decisions", DecisionLogProvider(memory_dir=temp_memory_dir))
        
        combined = registry.get_all_context()
        
        assert "## PROJECT CONTEXT" in combined
        assert "## COMPANY CONVENTIONS" in combined
        assert "## ARCHITECTURAL DECISIONS" in combined
    
    def test_refresh_all(self, sample_company_md):
        """Test refreshing all providers."""
        registry = ContextProviderRegistry()
        
        company_provider = CompanyConventionsProvider(company_md_path=sample_company_md)
        company_provider.get_context()  # Load content
        
        registry.register("company", company_provider)
        
        # Modify the file
        sample_company_md.write_text("# Updated\n\nNew content.")
        
        registry.refresh_all()
        
        context = company_provider.get_context()
        assert "Updated" in context
    
    def test_create_default_registry(self, temp_workspace, sample_company_md, temp_memory_dir, temp_handoffs_dir):
        """Test creating a default registry with all providers."""
        # Use actual directories
        import vsc.context_providers as cp
        original_vsc_root = cp.VSC_ROOT
        original_memory = cp.MEMORY_DIR
        original_handoffs = cp.HANDOFFS_DIR
        
        # Create temp directories in the actual structure
        temp_vsc = temp_workspace / ".vsc"
        temp_vsc.mkdir()
        (temp_vsc / "company.md").write_text(sample_company_md.read_text())
        
        cp.VSC_ROOT = temp_vsc
        cp.MEMORY_DIR = temp_memory_dir
        cp.HANDOFFS_DIR = temp_handoffs_dir
        cp.WORKSPACE_DIR = temp_workspace
        
        try:
            # Call on an instance, not on the class
            registry_instance = ContextProviderRegistry()
            registry = registry_instance.create_default_registry(
                workspace_dir=temp_workspace
            )
            
            assert registry.get("project") is not None
            assert registry.get("company") is not None
            assert registry.get("decisions") is not None
            assert registry.get("handoff") is not None
        finally:
            cp.VSC_ROOT = original_vsc_root
            cp.MEMORY_DIR = original_memory
            cp.HANDOFFS_DIR = original_handoffs

    def test_build_contextualized_message(self, temp_workspace, sample_company_md, temp_memory_dir):
        """Test building a contextualized message with all providers."""
        registry = ContextProviderRegistry()
        
        # Create GOAL.md
        (temp_workspace / "GOAL.md").write_text("# Test Project")
        
        # Register providers
        registry.register("project", ProjectContextProvider(workspace_dir=temp_workspace))
        registry.register("company", CompanyConventionsProvider(company_md_path=sample_company_md))
        registry.register("decisions", DecisionLogProvider(memory_dir=temp_memory_dir))
        
        message = registry.build_contextualized_message(
            "Implement login feature",
            agent_name="coder",
        )
        
        assert "## CONTEXT FROM MEMORY LAYER" in message
        assert "## PROJECT CONTEXT" in message
        assert "## COMPANY CONVENTIONS" in message
        assert "## YOUR TASK" in message
        assert "Implement login feature" in message
    
    def test_build_contextualized_message_empty_providers(self):
        """Test building message when no providers registered."""
        registry = ContextProviderRegistry()
        
        message = registry.build_contextualized_message("Test message")
        
        assert message == "Test message"  # No context prepended
    
    def test_update_phase(self, temp_workspace):
        """Test updating the pipeline phase."""
        registry = ContextProviderRegistry()
        project_provider = ProjectContextProvider(workspace_dir=temp_workspace)
        registry.register("project", project_provider)
        
        registry.update_phase("SPEC_IN_PROGRESS")
        
        assert project_provider._phase == "SPEC_IN_PROGRESS"
    
    def test_update_phase_no_project_provider(self):
        """Test update_phase when no project provider registered."""
        registry = ContextProviderRegistry()
        
        # Should not raise
        registry.update_phase("SPEC_IN_PROGRESS")
    
    def test_set_active_spec(self, temp_workspace, sample_spec_content):
        """Test setting the active spec path."""
        registry = ContextProviderRegistry()
        project_provider = ProjectContextProvider(workspace_dir=temp_workspace)
        registry.register("project", project_provider)
        
        # Create spec file
        spec_path = temp_workspace / "SPEC.md"
        spec_path.write_text(sample_spec_content)
        
        registry.set_active_spec("SPEC.md")
        
        assert project_provider._active_spec_path == "SPEC.md"
    
    def test_record_handoff(self, temp_handoffs_dir):
        """Test recording a handoff document."""
        import vsc.context_providers as cp
        original_handoffs = cp.HANDOFFS_DIR
        cp.HANDOFFS_DIR = temp_handoffs_dir
        
        registry = ContextProviderRegistry()
        handoff_provider = PhaseHandoffProvider(handoffs_dir=temp_handoffs_dir)
        registry.register("handoff", handoff_provider)
        
        handoff = SpecHandoff(
            spec_path="SPEC.md",
            feature_name="Test Feature",
        )
        
        registry.record_handoff(handoff)
        
        assert handoff_provider._current_handoff == handoff
        assert (temp_handoffs_dir / "spec_handoff.md").exists()
        
        cp.HANDOFFS_DIR = original_handoffs
    
    def test_record_decision(self, temp_memory_dir):
        """Test recording an architectural decision."""
        registry = ContextProviderRegistry()
        decisions_provider = DecisionLogProvider(memory_dir=temp_memory_dir)
        registry.register("decisions", decisions_provider)
        
        registry.record_decision(
            decision="Use REST API",
            rationale="Industry standard",
            decided_by="architect",
            approved_by="human",
        )
        
        assert len(decisions_provider._decisions) == 1
        assert decisions_provider._decisions[0]["decision"] == "Use REST API"


# =============================================================================
# Golden File Tests for Handoff Documents
# =============================================================================

class TestSpecHandoffGoldenFile:
    """Golden file tests for SpecHandoff document format."""
    
    def test_spec_handoff_format(self):
        """Test SpecHandoff produces expected format."""
        handoff = SpecHandoff(
            spec_path="specs/auth_feature.md",
            feature_name="User Authentication",
            timestamp="2024-01-15T10:30:00Z",
        )
        
        markdown = handoff.to_markdown()
        lines = markdown.split("\n")
        
        # Check header format
        assert lines[0] == "# SPEC HANDOFF: User Authentication"
        assert lines[2] == "**SPEC.md:** specs/auth_feature.md"
        
        # Check sections exist
        assert any("# Handoff: SPEC" in line for line in lines)
        assert any("**From:** architect" in line for line in lines)
        assert any("**To:** coder" in line for line in lines)
        assert any("## Input Artifacts" in line for line in lines)
        assert any("## Expected Output Artifacts" in line for line in lines)
        assert any("## Success Criteria" in line for line in lines)
        assert any("## Escalation Path" in line for line in lines)
    
    def test_spec_handoff_contains_required_artifacts(self):
        """Test SpecHandoff includes required artifacts."""
        handoff = SpecHandoff(
            spec_path="specs/feature.md",
            feature_name="Test",
        )
        
        markdown = handoff.to_markdown()
        
        assert "specs/feature.md" in markdown
        assert "src/" in markdown
        assert "All code files created in src/ directory" in handoff.success_criteria
        assert "Code matches the specification in SPEC.md" in handoff.success_criteria


class TestCodeHandoffGoldenFile:
    """Golden file tests for CodeHandoff document format."""
    
    def test_code_handoff_format(self):
        """Test CodeHandoff produces expected format."""
        handoff = CodeHandoff(
            spec_path="SPEC.md",
            code_files=["src/auth.py", "src/token.py"],
            test_files=["tests/test_auth.py"],
            timestamp="2024-01-15T11:00:00Z",
        )
        
        markdown = handoff.to_markdown()
        lines = markdown.split("\n")
        
        # Check header
        assert "# CODE HANDOFF" in lines[0]
        assert "**SPEC.md:** SPEC.md" in lines
        
        # Check code files section
        code_section_found = False
        for i, line in enumerate(lines):
            if "**Code Files:**" in line:
                code_section_found = True
                assert "- src/auth.py" in lines[i+1]
                assert "- src/token.py" in lines[i+2]
                break
        assert code_section_found
        
        # Check test files section
        test_section_found = False
        for i, line in enumerate(lines):
            if "**Test Files:**" in line:
                test_section_found = True
                assert "- tests/test_auth.py" in lines[i+1]
                break
        assert test_section_found
    
    def test_code_handoff_required_criteria(self):
        """Test CodeHandoff includes required success criteria."""
        handoff = CodeHandoff(
            spec_path="SPEC.md",
            code_files=["src/main.py"],
        )
        
        assert "Code compiles/runs without errors" in handoff.success_criteria
        assert "Implementation matches SPEC.md requirements" in handoff.success_criteria
        assert "Code follows project style guidelines" in handoff.success_criteria


class TestReviewHandoffGoldenFile:
    """Golden file tests for ReviewHandoff document format."""
    
    def test_review_handoff_approved_format(self):
        """Test ReviewHandoff with APPROVED verdict."""
        handoff = ReviewHandoff(
            verdict="APPROVED",
            feedback="All requirements met.",
            spec_path="SPEC.md",
            code_files=["src/feature.py"],
        )
        
        markdown = handoff.to_markdown()
        
        assert "**Verdict:** APPROVED" in markdown
        assert "**Feedback:**" in markdown
        assert "All requirements met." in markdown
        assert "src/feature.py" in markdown
        assert handoff.to_agent == "coder"
    
    def test_review_handoff_rejected_format(self):
        """Test ReviewHandoff with REJECTED verdict."""
        handoff = ReviewHandoff(
            verdict="REJECTED",
            feedback="Critical security issue.",
            spec_path="SPEC.md",
            code_files=["src/feature.py"],
        )
        
        assert handoff.to_agent == "coordinator"
        
        markdown = handoff.to_markdown()
        
        assert "**Verdict:** REJECTED" in markdown
        assert "Critical security issue." in markdown
    
    def test_review_handoff_changes_format(self):
        """Test ReviewHandoff with CHANGES_REQUESTED verdict."""
        handoff = ReviewHandoff(
            verdict="CHANGES_REQUESTED",
            feedback="Please improve error handling.",
            spec_path="SPEC.md",
            code_files=["src/feature.py"],
            changes_requested=["Add validation", "Improve logging"],
        )
        
        markdown = handoff.to_markdown()
        
        assert "**Verdict:** CHANGES_REQUESTED" in markdown
        assert "**Changes Requested:**" in markdown
        assert "- Add validation" in markdown
        assert "- Improve logging" in markdown


class TestTestHandoffGoldenFile:
    """Golden file tests for TestHandoff document format."""
    
    def test_test_handoff_pass_format(self):
        """Test TestHandoff with passing tests."""
        handoff = TestHandoff(
            spec_path="SPEC.md",
            test_results="15 passed, 0 failed, 0 skipped",
            test_files=["tests/test_feature.py"],
            all_passed=True,
            timestamp="2024-01-15T12:00:00Z",
        )
        
        markdown = handoff.to_markdown()
        
        assert "# TEST HANDOFF" in markdown
        assert "**Result:** PASS" in markdown
        assert "tests/test_feature.py" in markdown
        assert "15 passed, 0 failed, 0 skipped" in markdown
    
    def test_test_handoff_fail_format(self):
        """Test TestHandoff with failing tests."""
        handoff = TestHandoff(
            spec_path="SPEC.md",
            test_results="12 passed, 3 failed",
            test_files=["tests/test_feature.py"],
            all_passed=False,
        )
        
        markdown = handoff.to_markdown()
        
        assert "**Result:** FAIL" in markdown
        assert "12 passed, 3 failed" in markdown
    
    def test_test_handoff_includes_test_output(self):
        """Test TestHandoff includes test output section."""
        handoff = TestHandoff(
            spec_path="SPEC.md",
            test_results="=== Test Results ===\nPASS: test_login\nFAIL: test_logout",
            test_files=["tests/test_auth.py"],
            all_passed=False,
        )
        
        markdown = handoff.to_markdown()
        
        assert "**Test Output:**" in markdown
        assert "=== Test Results ===" in markdown
        assert "PASS: test_login" in markdown


# =============================================================================
# Handoff Document Edge Cases
# =============================================================================

class TestHandoffDocumentEdgeCases:
    """Tests for edge cases in handoff documents."""
    
    def test_handoff_empty_artifacts(self):
        """Test handoff with empty artifacts lists."""
        handoff = HandoffDocument(
            phase=HandoffPhase.SPEC,
            from_agent="architect",
            to_agent="coder",
            timestamp="2024-01-01T00:00:00Z",
            input_artifacts=[],
            output_artifacts=[],
            success_criteria=[],
        )
        
        markdown = handoff.to_markdown()
        
        # Empty sections should not appear
        assert "## Input Artifacts" not in markdown
        assert "## Expected Output Artifacts" not in markdown
        assert "## Success Criteria" not in markdown
    
    def test_handoff_with_metadata(self):
        """Test handoff with metadata."""
        handoff = SpecHandoff(
            spec_path="SPEC.md",
            feature_name="Test",
            metadata={
                "priority": "high",
                "estimated_hours": 8,
                "reviewer": "senior_dev",
            },
        )
        
        markdown = handoff.to_markdown()
        
        assert "## Metadata" in markdown
        assert "**priority:** high" in markdown
        assert "**estimated_hours:** 8" in markdown
        assert "**reviewer:** senior_dev" in markdown
    
    def test_spec_handoff_default_timestamp(self):
        """Test SpecHandoff generates timestamp if not provided."""
        handoff = SpecHandoff(
            spec_path="SPEC.md",
            feature_name="Test",
        )
        
        assert handoff.timestamp is not None
        # Should be a valid ISO format timestamp
        assert "T" in handoff.timestamp  # ISO format contains T

    def test_decision_log_persists_multiple(self, temp_memory_dir):
        """Test multiple decisions are persisted correctly."""
        provider = DecisionLogProvider(memory_dir=temp_memory_dir)
        
        provider.add_decision(
            decision="Decision 1",
            rationale="Reason 1",
            decided_by="architect",
        )
        provider.add_decision(
            decision="Decision 2",
            rationale="Reason 2",
            decided_by="coder",
        )
        
        # Reload and verify
        provider2 = DecisionLogProvider(memory_dir=temp_memory_dir)
        provider2._load_decisions()
        
        assert len(provider2._decisions) == 2
        assert provider2._decisions[0]["decision"] == "Decision 1"
        assert provider2._decisions[1]["decision"] == "Decision 2"

    def test_registry_handles_provider_exception(self, temp_workspace):
        """Test registry gracefully handles provider exceptions."""
        registry = ContextProviderRegistry()
        
        class FailingProvider(ContextProvider):
            def get_context(self) -> str:
                raise RuntimeError("Provider failed")
            
            def refresh(self) -> None:
                pass
        
        registry.register("failing", FailingProvider())
        
        # Should not raise, should return empty string
        context = registry.get_all_context()
        
        assert context == ""


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
