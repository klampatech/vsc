"""
VSC Context Providers

Proactive context injection for VSC agents before every agent run.
Pushes relevant context from memory layer to agent context.

Context Providers:
- ProjectContextProvider: current phase, goal, active spec
- CompanyConventionsProvider: coding standards from .vsc/company.md
- DecisionLogProvider: recent architectural decisions
- PhaseHandoffProvider: previous phase output

Handoff Documents:
- SpecHandoff: Architect → Coder
- CodeHandoff: Coder → Reviewer
- ReviewHandoff: Reviewer → Coder (or → Tester)
- TestHandoff: Tester → Coordinator
"""

import logging
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from pathlib import Path
from typing import Any, Optional

from pydantic import BaseModel, Field

from vsc_config import (
    WORKSPACE_DIR,
    VSC_ROOT,
    MEMORY_DIR,
    HANDOFFS_DIR,
)


logger = logging.getLogger(__name__)


# =============================================================================
# Handoff Document Types
# =============================================================================

class HandoffPhase(Enum):
    """Phases in the VSC pipeline."""
    SPEC = "spec"
    IMPLEMENTATION = "implementation"
    REVIEW = "review"
    TEST = "test"
    DELIVERY = "delivery"


@dataclass
class HandoffDocument:
    """
    Base class for handoff documents between pipeline phases.
    
    Each handoff includes:
    - Phase identifier
    - Input artifacts (file paths or content references)
    - Success criteria
    - Escalation path
    """
    phase: HandoffPhase
    from_agent: str
    to_agent: str
    timestamp: str
    input_artifacts: list[str] = field(default_factory=list)
    output_artifacts: list[str] = field(default_factory=list)
    success_criteria: list[str] = field(default_factory=list)
    escalation_path: str = ""
    metadata: dict[str, Any] = field(default_factory=dict)
    
    def to_markdown(self) -> str:
        """Convert handoff document to markdown format."""
        lines = [
            f"# Handoff: {self.phase.value.upper()}",
            f"",
            f"**From:** {self.from_agent}",
            f"**To:** {self.to_agent}",
            f"**Timestamp:** {self.timestamp}",
            f"",
        ]
        
        if self.input_artifacts:
            lines.append("## Input Artifacts")
            for artifact in self.input_artifacts:
                lines.append(f"- {artifact}")
            lines.append("")
        
        if self.output_artifacts:
            lines.append("## Expected Output Artifacts")
            for artifact in self.output_artifacts:
                lines.append(f"- {artifact}")
            lines.append("")
        
        if self.success_criteria:
            lines.append("## Success Criteria")
            for criterion in self.success_criteria:
                lines.append(f"- {criterion}")
            lines.append("")
        
        if self.escalation_path:
            lines.append("## Escalation Path")
            lines.append(self.escalation_path)
            lines.append("")
        
        if self.metadata:
            lines.append("## Metadata")
            for key, value in self.metadata.items():
                lines.append(f"- **{key}:** {value}")
            lines.append("")
        
        return "\n".join(lines)
    
    def save(self, path: Optional[Path] = None) -> Path:
        """
        Save the handoff document to a file.
        
        Args:
            path: Optional path. Defaults to .vsc/handoffs/<phase>_handoff.md
            
        Returns:
            Path where the document was saved.
        """
        if path is None:
            HANDOFFS_DIR.mkdir(parents=True, exist_ok=True)
            path = HANDOFFS_DIR / f"{self.phase.value}_handoff.md"
        
        path.write_text(self.to_markdown())
        logger.info(f"Saved handoff document to {path}")
        return path


class SpecHandoff(HandoffDocument):
    """Handoff from Architect to Coder."""
    
    def __init__(
        self,
        spec_path: str,
        feature_name: str,
        timestamp: Optional[str] = None,
        metadata: Optional[dict[str, Any]] = None,
    ):
        if timestamp is None:
            timestamp = datetime.now(timezone.utc).isoformat()
        
        super().__init__(
            phase=HandoffPhase.SPEC,
            from_agent="architect",
            to_agent="coder",
            timestamp=timestamp,
            input_artifacts=[spec_path],
            output_artifacts=["src/"],
            success_criteria=[
                "All code files created in src/ directory",
                "Code matches the specification in SPEC.md",
                "No TODO comments or placeholder code",
                "Tests written alongside implementation",
            ],
            escalation_path=(
                "On failure: Route back to Architect for clarification. "
                "Human operator reviews any disputed requirements."
            ),
            metadata=metadata or {},
        )
        self.spec_path = spec_path
        self.feature_name = feature_name
    
    def to_markdown(self) -> str:
        """Generate spec handoff markdown."""
        base = super().to_markdown()
        
        # Prepend spec-specific header
        header = f"""# SPEC HANDOFF: {self.feature_name}

**SPEC.md:** {self.spec_path}

"""
        return header + base


class CodeHandoff(HandoffDocument):
    """Handoff from Coder to Reviewer."""
    
    def __init__(
        self,
        spec_path: str,
        code_files: list[str],
        test_files: Optional[list[str]] = None,
        timestamp: Optional[str] = None,
        metadata: Optional[dict[str, Any]] = None,
    ):
        if timestamp is None:
            timestamp = datetime.now(timezone.utc).isoformat()
        
        test_files = test_files or []
        
        super().__init__(
            phase=HandoffPhase.IMPLEMENTATION,
            from_agent="coder",
            to_agent="reviewer",
            timestamp=timestamp,
            input_artifacts=[spec_path] + code_files,
            output_artifacts=test_files,
            success_criteria=[
                "Code compiles/runs without errors",
                "Implementation matches SPEC.md requirements",
                "Code follows project style guidelines",
                "Tests pass and provide adequate coverage",
            ],
            escalation_path=(
                "On REJECTED: Route back to Coder with specific feedback. "
                "On CHANGES_REQUESTED: Coder addresses feedback, then re-submits. "
                "On APPROVED: Proceed to Tester."
            ),
            metadata=metadata or {},
        )
        self.spec_path = spec_path
        self.code_files = code_files
        self.test_files = test_files
    
    def to_markdown(self) -> str:
        """Generate code handoff markdown."""
        base = super().to_markdown()
        
        # Prepend code-specific header
        header = f"""# CODE HANDOFF

**SPEC.md:** {self.spec_path}

**Code Files:**
"""
        for f in self.code_files:
            header += f"- {f}\n"
        
        if self.test_files:
            header += "\n**Test Files:**\n"
            for f in self.test_files:
                header += f"- {f}\n"
        
        header += "\n"
        return header + base


class ReviewHandoff(HandoffDocument):
    """Handoff from Reviewer to Coder (changes) or Tester (approved)."""
    
    def __init__(
        self,
        verdict: str,
        feedback: str,
        spec_path: str,
        code_files: list[str],
        changes_requested: Optional[list[str]] = None,
        timestamp: Optional[str] = None,
        metadata: Optional[dict[str, Any]] = None,
    ):
        if timestamp is None:
            timestamp = datetime.now(timezone.utc).isoformat()
        
        changes_requested = changes_requested or []
        
        # Determine recipient based on verdict
        if verdict.upper() in ("APPROVED", "CHANGES_REQUESTED"):
            to_agent = "coder"
        else:
            to_agent = "coordinator"
        
        super().__init__(
            phase=HandoffPhase.REVIEW,
            from_agent="reviewer",
            to_agent=to_agent,
            timestamp=timestamp,
            input_artifacts=[spec_path] + code_files,
            success_criteria=[
                f"Verdict: {verdict}",
                f"Feedback addressed: {feedback}",
            ],
            escalation_path=(
                "On REJECTED: Human operator decides: abort, rework, or modify scope."
            ),
            metadata=metadata or {},
        )
        self.verdict = verdict
        self.feedback = feedback
        self.spec_path = spec_path
        self.code_files = code_files
        self.changes_requested = changes_requested
    
    def to_markdown(self) -> str:
        """Generate review handoff markdown."""
        base = super().to_markdown()
        
        # Prepend review-specific header
        header = f"""# REVIEW HANDOFF

**Verdict:** {self.verdict}

**Feedback:**
{self.feedback}

**Code Files Under Review:**
"""
        for f in self.code_files:
            header += f"- {f}\n"
        
        if self.changes_requested:
            header += "\n**Changes Requested:**\n"
            for change in self.changes_requested:
                header += f"- {change}\n"
        
        header += "\n"
        return header + base


class TestHandoff(HandoffDocument):
    """Handoff from Tester to Coordinator."""
    
    def __init__(
        self,
        spec_path: str,
        test_results: str,
        test_files: list[str],
        all_passed: bool,
        timestamp: Optional[str] = None,
        metadata: Optional[dict[str, Any]] = None,
    ):
        if timestamp is None:
            timestamp = datetime.now(timezone.utc).isoformat()
        
        super().__init__(
            phase=HandoffPhase.TEST,
            from_agent="tester",
            to_agent="coordinator",
            timestamp=timestamp,
            input_artifacts=[spec_path] + test_files,
            success_criteria=[
                f"All tests passed: {all_passed}",
                "Test output captured and reviewed",
            ],
            escalation_path=(
                "On failure: Route back to Coder with failing test details. "
                "On success: Proceed to final delivery approval."
            ),
            metadata=metadata or {},
        )
        self.spec_path = spec_path
        self.test_results = test_results
        self.test_files = test_files
        self.all_passed = all_passed
    
    def to_markdown(self) -> str:
        """Generate test handoff markdown."""
        base = super().to_markdown()
        
        # Prepend test-specific header
        header = f"""# TEST HANDOFF

**Result:** {"PASS" if self.all_passed else "FAIL"}

**Test Files:**
"""
        for f in self.test_files:
            header += f"- {f}\n"
        
        header += f"""
**Test Output:**
```
{self.test_results}
```

"""
        return header + base


# =============================================================================
# Context Provider Interface
# =============================================================================

class ContextProvider(ABC):
    """Abstract base class for context providers."""
    
    @abstractmethod
    def get_context(self) -> str:
        """Get the context string to inject."""
        pass
    
    @abstractmethod
    def refresh(self) -> None:
        """Refresh the context (e.g., reload from disk)."""
        pass


# =============================================================================
# ProjectContextProvider
# =============================================================================

class ProjectContextProvider(ContextProvider):
    """
    Provides current project context to agents.
    
    Includes:
    - Current phase in the pipeline
    - Project goal from GOAL.md
    - Active spec file path and content
    """
    
    def __init__(
        self,
        workspace_dir: Optional[Path] = None,
        phase: Optional[str] = None,
        active_spec_path: Optional[str] = None,
    ):
        self._workspace_dir = workspace_dir or WORKSPACE_DIR
        self._phase = phase or "IDLE"
        self._active_spec_path = active_spec_path
        self._goal_content: Optional[str] = None
        self._spec_content: Optional[str] = None
    
    def set_phase(self, phase: str) -> None:
        """Update the current pipeline phase."""
        self._phase = phase
        logger.info(f"ProjectContextProvider phase set to: {phase}")
    
    def set_active_spec(self, spec_path: str) -> None:
        """Set the active spec file path and load its content."""
        self._active_spec_path = spec_path
        self._load_spec_content()
    
    def _load_goal_content(self) -> str:
        """Load GOAL.md content."""
        goal_path = self._workspace_dir / "GOAL.md"
        if goal_path.exists():
            self._goal_content = goal_path.read_text()
        else:
            self._goal_content = "No GOAL.md found in project root."
        return self._goal_content
    
    def _load_spec_content(self) -> str:
        """Load active spec content."""
        if self._active_spec_path:
            spec_path = self._workspace_dir / self._active_spec_path
            if spec_path.exists():
                self._spec_content = spec_path.read_text()
            else:
                self._spec_content = f"Spec file not found: {self._active_spec_path}"
        else:
            self._spec_content = "No active spec."
        return self._spec_content
    
    def get_context(self) -> str:
        """Get the project context string."""
        goal = self._goal_content or self._load_goal_content()
        
        context_parts = [
            "## PROJECT CONTEXT",
            "",
            f"**Current Phase:** {self._phase}",
            "",
            "### Project Goal",
            goal[:1000],  # Truncate if very long
        ]
        
        if self._active_spec_path:
            spec = self._spec_content or self._load_spec_content()
            context_parts.extend([
                "",
                f"### Active Spec ({self._active_spec_path})",
                spec[:2000],  # Truncate if very long
            ])
        
        return "\n".join(context_parts)
    
    def refresh(self) -> None:
        """Refresh context by reloading files."""
        self._goal_content = None
        self._spec_content = None
        self._load_goal_content()
        if self._active_spec_path:
            self._load_spec_content()


# =============================================================================
# CompanyConventionsProvider
# =============================================================================

class CompanyConventionsProvider(ContextProvider):
    """
    Provides company coding conventions to agents.
    
    Loads from .vsc/company.md which contains:
    - Coding standards
    - Agent responsibilities
    - Git workflow rules
    - Error handling guidelines
    """
    
    def __init__(
        self,
        company_md_path: Optional[Path] = None,
        memory_dir: Optional[Path] = None,
    ):
        self._company_md_path = company_md_path or (VSC_ROOT / "company.md")
        self._memory_dir = memory_dir or MEMORY_DIR
        self._conventions_content: Optional[str] = None
    
    def get_context(self) -> str:
        """Get the company conventions context string."""
        if self._conventions_content is None:
            self._load_conventions()
        
        return f"""## COMPANY CONVENTIONS

{self._conventions_content or "No company conventions loaded."}

---
*Loaded from {self._company_md_path}*"""
    
    def _load_conventions(self) -> str:
        """Load company conventions from file."""
        if self._company_md_path.exists():
            self._conventions_content = self._company_md_path.read_text()
        else:
            self._conventions_content = (
                "Company conventions file not found. "
                "Please create .vsc/company.md with coding standards."
            )
        return self._conventions_content
    
    def refresh(self) -> None:
        """Refresh conventions by reloading from file."""
        self._conventions_content = None
        self._load_conventions()


# =============================================================================
# DecisionLogProvider
# =============================================================================

class DecisionLogProvider(ContextProvider):
    """
    Provides recent architectural decisions to agents.
    
    Reads from .vsc/memory/decisions.json or maintains
    an in-memory log of recent decisions.
    """
    
    def __init__(
        self,
        memory_dir: Optional[Path] = None,
    ):
        self._memory_dir = memory_dir or MEMORY_DIR
        self._decisions: list[dict[str, Any]] = []
        self._decisions_file = self._memory_dir / "decisions.json"
    
    def add_decision(
        self,
        decision: str,
        rationale: str,
        decided_by: str,
        approved_by: Optional[str] = None,
    ) -> None:
        """
        Add a new architectural decision to the log.
        
        Args:
            decision: The decision made
            rationale: Why this decision was made
            decided_by: Agent or person who made the decision
            approved_by: Optional approver (e.g., human operator)
        """
        import uuid
        
        decision_entry = {
            "id": str(uuid.uuid4())[:8],
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "decision": decision,
            "rationale": rationale,
            "decided_by": decided_by,
            "approved_by": approved_by,
        }
        
        self._decisions.append(decision_entry)
        self._save_decisions()
        logger.info(f"Added decision: {decision_entry['id']} - {decision[:50]}")
    
    def get_recent_decisions(self, limit: int = 10) -> list[dict[str, Any]]:
        """Get the most recent decisions."""
        return self._decisions[-limit:]
    
    def _save_decisions(self) -> None:
        """Save decisions to file."""
        import json
        
        self._memory_dir.mkdir(parents=True, exist_ok=True)
        
        with open(self._decisions_file, "w") as f:
            json.dump(self._decisions, f, indent=2)
        
        logger.info(f"Saved {len(self._decisions)} decisions to {self._decisions_file}")
    
    def _load_decisions(self) -> None:
        """Load decisions from file."""
        if self._decisions_file.exists():
            import json
            with open(self._decisions_file, "r") as f:
                self._decisions = json.load(f)
            logger.info(f"Loaded {len(self._decisions)} decisions from {self._decisions_file}")
    
    def get_context(self) -> str:
        """Get the recent architectural decisions as context string."""
        if not self._decisions and self._decisions_file.exists():
            self._load_decisions()
        
        recent = self.get_recent_decisions()
        
        if not recent:
            return """## ARCHITECTURAL DECISIONS

No architectural decisions recorded yet."""
        
        lines = ["## ARCHITECTURAL DECISIONS", "", f"*{len(self._decisions)} total decisions*", ""]
        
        for decision in reversed(recent[-5:]):  # Show last 5 decisions
            lines.append(f"### {decision['id']} - {decision['decided_by']}")
            lines.append(f"**Timestamp:** {decision['timestamp']}")
            lines.append(f"**Decision:** {decision['decision']}")
            lines.append(f"**Rationale:** {decision['rationale']}")
            if decision.get('approved_by'):
                lines.append(f"**Approved By:** {decision['approved_by']}")
            lines.append("")
        
        return "\n".join(lines)
    
    def refresh(self) -> None:
        """Refresh decisions by reloading from file."""
        self._decisions = []
        self._load_decisions()


# =============================================================================
# PhaseHandoffProvider
# =============================================================================

class PhaseHandoffProvider(ContextProvider):
    """
    Provides context about the previous phase handoff.
    
    Reads the most recent handoff document to give agents
    visibility into what was handed off from the previous phase.
    """
    
    def __init__(
        self,
        handoffs_dir: Optional[Path] = None,
    ):
        self._handoffs_dir = handoffs_dir or HANDOFFS_DIR
        self._current_handoff: Optional[HandoffDocument] = None
        self._handoff_content: Optional[str] = None
    
    def set_handoff(self, handoff: HandoffDocument) -> None:
        """Set the current handoff document."""
        self._current_handoff = handoff
        self._handoff_content = handoff.to_markdown()
    
    def get_latest_handoff(self) -> Optional[HandoffDocument]:
        """Get the most recent handoff document from disk."""
        if not self._handoffs_dir.exists():
            return None
        
        handoff_files = sorted(
            self._handoffs_dir.glob("*_handoff.md"),
            key=lambda p: p.stat().st_mtime,
            reverse=True
        )
        
        if not handoff_files:
            return None
        
        latest_file = handoff_files[0]
        return latest_file.read_text()
    
    def get_context(self) -> str:
        """Get the previous phase handoff as context string."""
        content = self._handoff_content
        
        if content is None:
            latest = self.get_latest_handoff()
            content = latest if latest else "No previous handoff found."
        
        return f"""## PREVIOUS PHASE HANDOFF

{content}

---
*Loaded from {self._handoffs_dir}*"""
    
    def refresh(self) -> None:
        """Refresh by reloading the latest handoff from disk."""
        self._handoff_content = None
        latest = self.get_latest_handoff()
        self._handoff_content = latest if latest else "No previous handoff found."


# =============================================================================
# Context Provider Registry
# =============================================================================

class ContextProviderRegistry:
    """
    Registry for all context providers.
    
    Manages registration and injection of context providers
    for all agents in the pipeline.
    """
    
    def __init__(self):
        self._providers: dict[str, ContextProvider] = {}
    
    def register(self, name: str, provider: ContextProvider) -> None:
        """Register a context provider with a name."""
        self._providers[name] = provider
        logger.info(f"Registered context provider: {name}")
    
    def get(self, name: str) -> Optional[ContextProvider]:
        """Get a registered context provider by name."""
        return self._providers.get(name)
    
    def get_all_context(self) -> str:
        """Get combined context from all providers."""
        contexts = []
        for name, provider in self._providers.items():
            try:
                context = provider.get_context()
                if context:
                    contexts.append(context)
            except Exception as e:
                logger.warning(f"Failed to get context from {name}: {e}")
        
        return "\n\n".join(contexts)
    
    def refresh_all(self) -> None:
        """Refresh all registered providers."""
        for provider in self._providers.values():
            try:
                provider.refresh()
            except Exception as e:
                logger.warning(f"Failed to refresh provider: {e}")
    
    @classmethod
    def create_default_registry(
        cls,
        workspace_dir: Optional[Path] = None,
    ) -> "ContextProviderRegistry":
        """
        Create a registry with all default VSC context providers.
        
        Args:
            workspace_dir: Optional workspace directory override.
            
        Returns:
            Configured ContextProviderRegistry with all providers.
        """
        registry = cls()
        
        workspace = workspace_dir or WORKSPACE_DIR
        
        # Project context
        registry.register(
            "project",
            ProjectContextProvider(workspace_dir=workspace)
        )
        
        # Company conventions
        registry.register(
            "company",
            CompanyConventionsProvider()
        )
        
        # Decision log
        registry.register(
            "decisions",
            DecisionLogProvider()
        )
        
        # Phase handoff
        registry.register(
            "handoff",
            PhaseHandoffProvider()
        )
        
        return registry

    def build_contextualized_message(
        self,
        message: str,
        agent_name: Optional[str] = None,
    ) -> str:
        """
        Build a message with context injected from all providers.
        
        This prepends context from all registered providers to the given
        message, ensuring agents have relevant context before processing.
        
        Args:
            message: The original message to send to the agent.
            agent_name: Optional agent name for agent-specific context.
            
        Returns:
            The message with context prepended.
        """
        context = self.get_all_context()
        
        if not context:
            return message
        
        return f"""## CONTEXT FROM MEMORY LAYER

{context}

---

## YOUR TASK

{message}"""

    def update_phase(self, phase: str) -> None:
        """
        Update the pipeline phase in the project context provider.
        
        Args:
            phase: The new pipeline phase.
        """
        project_provider = self.get("project")
        if project_provider and isinstance(project_provider, ProjectContextProvider):
            project_provider.set_phase(phase)

    def set_active_spec(self, spec_path: str) -> None:
        """
        Set the active spec path in the project context provider.
        
        Args:
            spec_path: Path to the active spec file.
        """
        project_provider = self.get("project")
        if project_provider and isinstance(project_provider, ProjectContextProvider):
            project_provider.set_active_spec(spec_path)

    def record_handoff(self, handoff: HandoffDocument) -> None:
        """
        Record a handoff in the phase handoff provider.
        
        Args:
            handoff: The handoff document to record.
        """
        handoff_provider = self.get("handoff")
        if handoff_provider and isinstance(handoff_provider, PhaseHandoffProvider):
            handoff_provider.set_handoff(handoff)
            # Also save to disk
            handoff.save()

    def record_decision(
        self,
        decision: str,
        rationale: str,
        decided_by: str,
        approved_by: Optional[str] = None,
    ) -> None:
        """
        Record an architectural decision.
        
        Args:
            decision: The decision made.
            rationale: Why this decision was made.
            decided_by: Agent or person who made the decision.
            approved_by: Optional approver.
        """
        decisions_provider = self.get("decisions")
        if decisions_provider and isinstance(decisions_provider, DecisionLogProvider):
            decisions_provider.add_decision(
                decision=decision,
                rationale=rationale,
                decided_by=decided_by,
                approved_by=approved_by,
            )
        
