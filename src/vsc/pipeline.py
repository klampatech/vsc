"""
VSC Pipeline - SequentialBuilder with HITL Gates

Main pipeline implementation using Microsoft Agent Framework's SequentialBuilder
with Human-in-the-Loop (HITL) gates for the Virtual Software Company.

Gates:
- Gate 1: Feature Request Approval (before Architect starts)
- Gate 2: SPEC.md Approval (after Architect completes, before Coder starts)
- Gate 3: Rejection Escalation (when Reviewer issues REJECTED)
- Gate 4: Final Delivery Approval (after all tests pass, before delivery)

Checkpoints:
- Saved at superstep boundaries (after each agent completes)
- Enables workflow resumption after interruptions
"""

import asyncio
import logging
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from agent_framework import Agent, Message
from agent_framework._workflows._checkpoint import (
    CheckpointStorage,
    FileCheckpointStorage,
    WorkflowCheckpoint,
)
from agent_framework._workflows._workflow import Workflow, WorkflowRunResult
from agent_framework._workflows._events import WorkflowEvent, WorkflowRunState
from agent_framework_orchestrations import SequentialBuilder
from agent_framework_orchestrations._orchestration_request_info import AgentRequestInfoResponse

from vsc_config import CHECKPOINTS_DIR, WORKSPACE_DIR
from vsc.agents import (
    create_architect_agent,
    create_coder_agent,
    create_reviewer_agent,
    create_tester_agent,
    create_minimax_client,
)
from vsc.gates import (
    GateManager,
    GateDecision,
    GateType,
    GateState,
    create_gate_manager,
)
from vsc.checkpoint_manager import CheckpointManager, create_checkpoint_manager
from vsc.observability import create_pipeline_logger, LogEventType
from vsc.context_providers import (
    ContextProviderRegistry,
    SpecHandoff,
    CodeHandoff,
    ReviewHandoff,
    TestHandoff,
)


logger = logging.getLogger(__name__)


# Pipeline phase names
class PipelinePhase:
    IDLE = "IDLE"
    SPEC_IN_PROGRESS = "SPEC_IN_PROGRESS"
    SPEC_COMPLETE = "SPEC_COMPLETE"
    IMPLEMENTATION_IN_PROGRESS = "IMPLEMENTATION_IN_PROGRESS"
    CODE_COMPLETE = "CODE_COMPLETE"
    REVIEW_IN_PROGRESS = "REVIEW_IN_PROGRESS"
    REVIEW_APPROVED = "REVIEW_APPROVED"
    REVIEW_CHANGES_REQUESTED = "REVIEW_CHANGES_REQUESTED"
    REVIEW_REJECTED = "REVIEW_REJECTED"
    TEST_IN_PROGRESS = "TEST_IN_PROGRESS"
    TEST_COMPLETE = "TEST_COMPLETE"
    DELIVERY_COMPLETE = "DELIVERY_COMPLETE"


class PipelineError(Exception):
    """Base exception for pipeline errors."""
    pass


class GateNotApprovedError(PipelineError):
    """Raised when a gate is not approved."""
    pass


class CheckpointError(PipelineError):
    """Raised when checkpoint operations fail."""
    pass


class VSCPipeline:
    """
    Virtual Software Company Pipeline.
    
    Implements a sequential agent workflow with human-in-the-loop gates:
    1. Feature Request → Gate 1 (Human Approval) → Architect writes SPEC.md
    2. Architect pauses for Gate 2 (SPEC.md Approval) → Coder implements code
    3. Reviewer reviews code → Gate 3 (Rejection Escalation on REJECTED)
    4. If APPROVED → Gate 4 (Final Delivery Approval) → Delivery
    
    Checkpoints are saved at superstep boundaries (after each agent completes).
    """
    
    def __init__(
        self,
        checkpoint_storage: Optional[CheckpointStorage] = None,
        gate_manager: Optional[GateManager] = None,
        checkpoint_manager: Optional[CheckpointManager] = None,
        context_registry: Optional[ContextProviderRegistry] = None,
        enable_gate_1: bool = True,
        enable_gate_2: bool = True,
        enable_gate_3: bool = True,
        enable_gate_4: bool = True,
        workflow_name: str = "vsc_pipeline",
    ):
        """
        Initialize the VSC Pipeline.
        
        Args:
            checkpoint_storage: Optional checkpoint storage.
            gate_manager: Optional gate manager for HITL.
            checkpoint_manager: Optional checkpoint manager.
            context_registry: Optional context provider registry.
            enable_gate_1: Enable Gate 1 (Feature Request Approval).
            enable_gate_2: Enable Gate 2 (SPEC.md Approval).
            enable_gate_3: Enable Gate 3 (Rejection Escalation).
            enable_gate_4: Enable Gate 4 (Final Delivery Approval).
            workflow_name: Name for this workflow instance.
        """
        self._checkpoint_storage = checkpoint_storage
        self._gate_manager = gate_manager or create_gate_manager()
        self._checkpoint_manager = checkpoint_manager or create_checkpoint_manager()
        self._context_registry = context_registry or ContextProviderRegistry.create_default_registry()
        self._workflow_name = workflow_name

        # Structured logger for observability
        self._log = create_pipeline_logger(workflow_name)
        
        # Gate enable/disable flags
        self._enable_gate_1 = enable_gate_1
        self._enable_gate_2 = enable_gate_2
        self._enable_gate_3 = enable_gate_3
        self._enable_gate_4 = enable_gate_4
        
        # Pipeline state
        self._phase = PipelinePhase.IDLE
        self._workflow: Optional[Workflow] = None
        self._current_checkpoint_id: Optional[str] = None
        self._pending_request_info: dict[str, WorkflowEvent] = {}
        self._iteration_count: int = 0
        
        # Setup checkpoint storage
        if self._checkpoint_storage is None:
            CHECKPOINTS_DIR.mkdir(parents=True, exist_ok=True)
            self._checkpoint_storage = FileCheckpointStorage(CHECKPOINTS_DIR)
        
        self._checkpoint_manager.set_workflow_name(workflow_name)
    
    @property
    def gate_manager(self) -> GateManager:
        """Get the gate manager."""
        return self._gate_manager
    
    @property
    def checkpoint_manager(self) -> CheckpointManager:
        """Get the checkpoint manager."""
        return self._checkpoint_manager
    
    @property
    def context_registry(self) -> ContextProviderRegistry:
        """Get the context provider registry."""
        return self._context_registry
    
    @property
    def phase(self) -> str:
        """Get current pipeline phase."""
        return self._phase
    
    @property
    def workflow_name(self) -> str:
        """Get the workflow name."""
        return self._workflow_name
    
    def _update_phase(self, new_phase: str) -> None:
        """Update the pipeline phase."""
        old_phase = self._phase
        self._phase = new_phase
        self._gate_manager.state.current_phase = new_phase
        self._context_registry.update_phase(new_phase)
        self._log.set_phase(new_phase)
    
    def _create_agents(self) -> dict[str, Agent]:
        """Create the VSC agents."""
        client = create_minimax_client()
        return {
            "architect": create_architect_agent(client),
            "coder": create_coder_agent(client),
            "reviewer": create_reviewer_agent(client),
            "tester": create_tester_agent(client),
        }
    
    def _build_workflow(
        self,
        agents: dict[str, Agent],
    ) -> Workflow:
        """
        Build the sequential workflow with request_info enabled for HIL gates.
        
        Args:
            agents: Dictionary of agent instances.
            
        Returns:
            A configured Workflow instance with request_info enabled.
        """
        participants = [
            agents["architect"],
            agents["coder"],
            agents["reviewer"],
        ]
        
        builder = SequentialBuilder(
            participants=participants,
            checkpoint_storage=self._checkpoint_storage,
        )
        
        # Enable request_info for HIL at specific gates:
        # - architect: pauses after architect for Gate 2 (SPEC approval)
        # - reviewer: pauses after reviewer for Gate 3 (rejection) or Gate 4 (final approval)
        # - coder: NO request_info (no gate between coder and reviewer)
        builder = builder.with_request_info(agents=["architect", "reviewer"])
        
        return builder.build()
    
    async def _save_checkpoint(
        self,
        workflow: Workflow,
        iteration: int = 0,
        metadata: Optional[dict] = None,
    ) -> str:
        """
        Save a checkpoint at a superstep boundary.
        
        Args:
            workflow: The workflow to checkpoint.
            iteration: Current iteration count.
            metadata: Optional metadata to store.
            
        Returns:
            The checkpoint ID.
        """
        try:
            checkpoint = WorkflowCheckpoint(
                workflow_name=self._workflow_name,
                graph_signature_hash=workflow.graph_signature_hash if hasattr(workflow, 'graph_signature_hash') else "unknown",
                iteration_count=iteration,
                metadata=metadata or {
                    "phase": self._phase,
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                },
            )
            
            checkpoint_id = await self._checkpoint_manager.save_checkpoint(checkpoint)
            self._current_checkpoint_id = checkpoint_id

            self._log.log_checkpoint_save(checkpoint_id, iteration)
            return checkpoint_id
            
        except Exception as e:
            logger.error(f"Failed to save checkpoint: {e}")
            raise CheckpointError(f"Checkpoint save failed: {e}") from e
    
    async def _gate_1_approval(self, feature_request: str) -> None:
        """
        Gate 1: Feature Request Approval.
        
        Called BEFORE the workflow starts to ensure human approves
        the feature request before any work begins.
        
        Note: This gate is checked BEFORE starting the workflow.
        If disabled, the workflow starts immediately.
        If enabled, we create a request and check if it can proceed.
        In a real implementation, this would pause and wait for human input.
        """
        if not self._enable_gate_1:
            logger.info("Gate 1 is disabled, proceeding...")
            self._gate_manager.state.feature_request_approved = GateDecision.APPROVED
            return
        
        request_id = f"gate1_{uuid.uuid4().hex[:8]}"
        self._gate_manager.create_request(
            gate_type=GateType.FEATURE_REQUEST,
            request_id=request_id,
            data={"feature_request": feature_request},
            description="Feature Request Approval",
            agent_name="coordinator",
        )
        
        logger.info(f"Gate 1 request created: {request_id}")
        
        # In a real implementation, this would pause and wait for human input
        # For now, we auto-approve if gate 1 is enabled but no response received
        # This allows testing without manual intervention
        if not self._gate_manager.can_proceed(GateType.FEATURE_REQUEST):
            logger.info("Gate 1 not yet approved, auto-approving for testing...")
            self._gate_manager.respond(request_id, GateDecision.APPROVED, "Auto-approved for testing")
    
    async def _gate_2_approval(self, spec_content: str) -> GateDecision:
        """
        Gate 2: SPEC.md Approval.
        
        Called when the workflow pauses after architect (before coder).
        The workflow is waiting for human approval to continue.
        
        Returns:
            The gate decision made.
        """
        if not self._enable_gate_2:
            logger.info("Gate 2 is disabled, proceeding...")
            self._gate_manager.state.spec_approved = GateDecision.APPROVED
            return GateDecision.APPROVED
        
        request_id = f"gate2_{uuid.uuid4().hex[:8]}"
        self._gate_manager.create_request(
            gate_type=GateType.SPEC_APPROVAL,
            request_id=request_id,
            data={"spec_content": spec_content},
            description="SPEC.md Approval - Review the spec before implementation",
            agent_name="architect",
        )
        
        logger.info(f"Gate 2 request created: {request_id}")
        
        # For testing: auto-approve if not yet approved
        if not self._gate_manager.can_proceed(GateType.SPEC_APPROVAL):
            logger.info("Gate 2 not yet approved, auto-approving for testing...")
            self._gate_manager.respond(request_id, GateDecision.APPROVED, "Auto-approved for testing")
            return GateDecision.APPROVED
        
        return self._gate_manager.get_decision(GateType.SPEC_APPROVAL)
    
    async def _gate_3_escalation(self, rejection_reason: str) -> GateDecision:
        """
        Gate 3: Rejection Escalation.
        
        Called when the reviewer issues REJECTED verdict.
        Human decides whether to abort, retry, or continue anyway.
        
        Returns:
            The gate decision made.
        """
        if not self._enable_gate_3:
            logger.warning("Gate 3 is disabled, treating rejection as fatal")
            self._gate_manager.state.rejection_escalation = GateDecision.REJECTED
            return GateDecision.REJECTED
        
        request_id = f"gate3_{uuid.uuid4().hex[:8]}"
        self._gate_manager.create_request(
            gate_type=GateType.REJECTION_ESCALATION,
            request_id=request_id,
            data={"rejection_reason": rejection_reason},
            description="Rejection Escalation - Decision Required",
            agent_name="reviewer",
        )
        
        logger.warning(f"Gate 3 escalation triggered: {request_id}")
        logger.warning(f"Rejection reason: {rejection_reason}")
        
        decision = self._gate_manager.get_decision(GateType.REJECTION_ESCALATION)
        
        # For testing: auto-approve if not yet decided
        if decision == GateDecision.PENDING:
            logger.info("Gate 3 not yet decided, auto-approving for testing...")
            self._gate_manager.respond(request_id, GateDecision.APPROVED, "Auto-approved for testing")
            return GateDecision.APPROVED
        
        return decision
    
    async def _gate_4_approval(self, test_results: str) -> GateDecision:
        """
        Gate 4: Final Delivery Approval.
        
        Called when all tests pass and human must approve final delivery.
        
        Returns:
            The gate decision made.
        """
        if not self._enable_gate_4:
            logger.info("Gate 4 is disabled, proceeding to delivery...")
            self._gate_manager.state.final_delivery_approved = GateDecision.APPROVED
            return GateDecision.APPROVED
        
        request_id = f"gate4_{uuid.uuid4().hex[:8]}"
        self._gate_manager.create_request(
            gate_type=GateType.FINAL_DELIVERY,
            request_id=request_id,
            data={"test_results": test_results},
            description="Final Delivery Approval",
            agent_name="tester",
        )
        
        logger.info(f"Gate 4 request created: {request_id}")
        
        # For testing: auto-approve if not yet approved
        if not self._gate_manager.can_proceed(GateType.FINAL_DELIVERY):
            logger.info("Gate 4 not yet approved, auto-approving for testing...")
            self._gate_manager.respond(request_id, GateDecision.APPROVED, "Auto-approved for testing")
            return GateDecision.APPROVED
        
        return self._gate_manager.get_decision(GateType.FINAL_DELIVERY)
    
    def _extract_verdict_from_result(
        self,
        result: WorkflowRunResult,
    ) -> tuple[Optional[GateDecision], Optional[str]]:
        """
        Extract the reviewer's verdict from the workflow result.
        
        Args:
            result: The workflow run result.
            
        Returns:
            Tuple of (verdict, feedback) or (None, None) if not found.
        """
        # Look through all events to find reviewer output
        for event in reversed(list(result)):
            # Check for data events from reviewer
            if event.type == "data" and event.executor_id and "reviewer" in event.executor_id.lower():
                content = str(event.data)
                verdict, feedback = self._gate_manager.parse_reviewer_verdict(content)
                if verdict != GateDecision.PENDING:
                    return verdict, feedback
            
            # Also check output events
            if event.type == "output" and event.executor_id and "reviewer" in event.executor_id.lower():
                content = str(event.data)
                verdict, feedback = self._gate_manager.parse_reviewer_verdict(content)
                if verdict != GateDecision.PENDING:
                    return verdict, feedback
        
        return None, None
    
    async def _handle_request_info_and_get_responses(
        self,
        result: WorkflowRunResult,
    ) -> dict[str, AgentRequestInfoResponse]:
        """
        Handle request_info events from the workflow and determine responses.
        
        When the workflow pauses for request_info, we need to:
        1. Identify which agent caused the pause (architect or reviewer)
        2. Check the appropriate gate
        3. Return the response to continue the workflow
        
        Args:
            result: The workflow run result containing request_info events.
            
        Returns:
            Dictionary mapping request_id to AgentRequestInfoResponse.
        """
        request_info_events = result.get_request_info_events()
        
        if not request_info_events:
            logger.info("No request_info events to handle")
            return {}
        
        logger.info(f"Handling {len(request_info_events)} request_info event(s)")
        responses: dict[str, AgentRequestInfoResponse] = {}
        
        for event in request_info_events:
            request_id = event.request_id
            source_id = event.source_executor_id
            
            logger.info(f"Request_info event: {request_id}, source: {source_id}")
            
            # Determine which gate this is based on the source agent
            if source_id and "architect" in source_id.lower():
                # Architect → Coder handover (SPEC complete)
                self._log.log_agent_handover("architect", "coder", "SPEC.md complete, proceeding to implementation")

                # Record the SPEC handoff
                spec_path = WORKSPACE_DIR / "SPEC.md"
                spec_content = spec_path.read_text() if spec_path.exists() else ""
                
                # Extract feature name from spec content if possible
                feature_name = "Unknown Feature"
                for line in spec_content.split('\n')[:5]:
                    if line.startswith('#') and 'Feature' in line:
                        feature_name = line.strip('# ').replace('Feature:', '').strip()
                        break
                
                spec_handoff = SpecHandoff(
                    spec_path="SPEC.md",
                    feature_name=feature_name,
                )
                self._context_registry.record_handoff(spec_handoff)
                self._context_registry.set_active_spec("SPEC.md")

                # This is Gate 2 - SPEC.md Approval
                self._update_phase(PipelinePhase.SPEC_COMPLETE)
                await self._gate_2_approval(spec_content)

                # Approve to continue workflow
                responses[request_id] = AgentRequestInfoResponse.approve()
                
            elif source_id and "reviewer" in source_id.lower():
                # This is Gate 3 (if REJECTED) or Gate 4 (if APPROVED)
                # First check if we can parse a verdict from the conversation
                verdict, feedback = self._extract_verdict_from_result(result)
                
                if verdict is not None:
                    self._gate_manager.state.last_reviewer_verdict = verdict
                    self._gate_manager.state.last_reviewer_feedback = feedback
                
                # Get code files from git status for the handoff
                from tools.git import git_status as fs_git_status, git_log as fs_git_log
                git_status_result = fs_git_status()
                code_files = git_status_result.staged_files + git_status_result.unstaged_files
                if not code_files:
                    code_files = ["src/"]  # Fallback
                
                if verdict == GateDecision.REJECTED:
                    self._update_phase(PipelinePhase.REVIEW_REJECTED)
                    
                    # Record ReviewHandoff with REJECTED verdict
                    review_handoff = ReviewHandoff(
                        verdict="REJECTED",
                        feedback=feedback or "Code rejected",
                        spec_path="SPEC.md",
                        code_files=code_files[:5],  # Limit to 5 files
                    )
                    self._context_registry.record_handoff(review_handoff)
                    
                    decision = await self._gate_3_escalation(feedback or "Unknown rejection")
                    if decision == GateDecision.APPROVED:
                        # Human approved despite rejection, continue
                        responses[request_id] = AgentRequestInfoResponse.approve()
                    elif decision == GateDecision.CHANGES_REQUESTED:
                        # Human requested changes, provide feedback
                        responses[request_id] = AgentRequestInfoResponse.from_strings([
                            f"Please address the following feedback: {feedback or 'See review comments'}"
                        ])
                    else:
                        # REJECTED - abort
                        raise PipelineError("Pipeline aborted due to rejection")
                        
                elif verdict == GateDecision.CHANGES_REQUESTED:
                    self._update_phase(PipelinePhase.REVIEW_CHANGES_REQUESTED)
                    
                    # Record ReviewHandoff with CHANGES_REQUESTED verdict
                    review_handoff = ReviewHandoff(
                        verdict="CHANGES_REQUESTED",
                        feedback=feedback or "Changes requested",
                        spec_path="SPEC.md",
                        code_files=code_files[:5],
                    )
                    self._context_registry.record_handoff(review_handoff)
                    
                    await self._gate_3_escalation(feedback or "Changes requested")
                    # Store the feedback for when we route back to coder
                    self._gate_manager.state.last_reviewer_feedback = feedback
                    # Return empty responses to end the workflow - we'll handle iteration in run()
                    responses[request_id] = AgentRequestInfoResponse.approve()
                else:
                    # APPROVED or couldn't determine                    # - treat as Gate 4 (final approval)
                    self._log.log_agent_handover("reviewer", "tester", "Code approved, proceeding to testing")
                    self._update_phase(PipelinePhase.REVIEW_APPROVED)
                    
                    # Record ReviewHandoff with APPROVED verdict
                    review_handoff = ReviewHandoff(
                        verdict="APPROVED",
                        feedback=feedback or "Code approved",
                        spec_path="SPEC.md",
                        code_files=code_files[:5],
                    )
                    self._context_registry.record_handoff(review_handoff)
                    
                    await self._gate_4_approval("All tests passed (simulated)")
                    responses[request_id] = AgentRequestInfoResponse.approve()
            else:
                logger.warning(f"Unexpected source_id for request_info: {source_id}")
                # Default to approving to not block the workflow
                responses[request_id] = AgentRequestInfoResponse.approve()
        
        return responses
    
    async def run(
        self,
        feature_request: str,
        checkpoint_id: Optional[str] = None,
    ) -> WorkflowRunResult:
        """
        Run the VSC pipeline.
        
        This method runs the workflow with proper HIL integration:
        - Gate 1 is checked before the workflow starts
        - After architect completes, workflow pauses for Gate 2
        - After reviewer completes, workflow pauses for Gate 3 or 4
        - Checkpoints are saved at superstep boundaries
        
        Args:
            feature_request: The feature request to implement.
            checkpoint_id: Optional checkpoint ID to restore from.
            
        Returns:
            WorkflowRunResult containing all events.
            
        Raises:
            GateNotApprovedError: If a gate is not approved.
            CheckpointError: If checkpoint operations fail.
        """
        self._log.log_pipeline_start(feature_request)

        # Gate 1: Feature Request Approval (before workflow starts)
        self._update_phase(PipelinePhase.SPEC_IN_PROGRESS)
        await self._gate_1_approval(feature_request)

        # Create agents
        agents = self._create_agents()

        # Restore from checkpoint if provided
        if checkpoint_id:
            self._log.log_checkpoint_restore(checkpoint_id)
            await self._checkpoint_manager.restore_from_checkpoint(checkpoint_id)
        
        # Build workflow with request_info for HIL gates
        self._workflow = self._build_workflow(agents)
        
        logger.info("Running architect → coder → reviewer pipeline")
        logger.info("HIL enabled: architect (Gate 2), reviewer (Gate 3/4)")
        
        # Inject context into the feature request message
        contextualized_request = self._context_registry.build_contextualized_message(
            feature_request,
            agent_name="architect",
        )
        
        # Initial run with the feature request message
        result = await self._workflow.run(
            message=contextualized_request,
            checkpoint_storage=self._checkpoint_storage,
        )
        
        # Handle request_info events and continue workflow if needed
        # The workflow may pause multiple times (once per request_info agent)
        max_iterations = 10  # Safety limit
        iteration = 0
        
        while iteration < max_iterations:
            iteration += 1
            self._iteration_count = iteration
            
            # Check if workflow has pending request_info events
            request_info_events = result.get_request_info_events()
            
            if not request_info_events:
                # No more pending requests, workflow is complete
                break
            
            logger.info(f"Workflow paused with {len(request_info_events)} pending request(s), iteration {iteration}")
            
            # Save checkpoint before handling request_info
            await self._save_checkpoint(
                self._workflow,
                iteration=iteration,
                metadata={"phase": self._phase, "type": "pre_request_info_response"}
            )
            
            # Handle the request_info events and get responses
            responses = await self._handle_request_info_and_get_responses(result)
            
            if not responses:
                logger.info("No responses generated, workflow will continue on its own")
                break
            
            # Continue workflow with responses to pending request_info events
            logger.info(f"Continuing workflow with {len(responses)} response(s)")
            result = await self._workflow.run(
                responses=responses,
                checkpoint_storage=self._checkpoint_storage,
            )
        
        # Final checkpoint after workflow completes
        await self._save_checkpoint(
            self._workflow,
            iteration=iteration,
            metadata={"phase": self._phase, "type": "workflow_complete"}
        )
        
        # Check if we need to handle CHANGES_REQUESTED iteration
        final_verdict = self._gate_manager.state.last_reviewer_verdict
        
        # Handle CHANGES_REQUESTED: loop back to coder with feedback
        while final_verdict == GateDecision.CHANGES_REQUESTED and iteration < max_iterations:
            iteration += 1
            self._iteration_count = iteration
            
            feedback = self._gate_manager.state.last_reviewer_feedback or "No specific feedback provided"
            
            logger.info(f"CHANGES_REQUESTED received - routing back to coder (iteration {iteration})")
            logger.info(f"Reviewer feedback: {feedback[:200]}...")
            
            # Update phase
            self._update_phase(PipelinePhase.IMPLEMENTATION_IN_PROGRESS)
            
            # Build message to coder with the review feedback
            coder_message = (
                f"The reviewer has requested changes. Please address the following feedback:\n\n"
                f"{feedback}\n\n"
                f"1. Read the SPEC.md to understand the requirements\n"
                f"2. Make the necessary code fixes\n"
                f"3. Run tests to verify your fixes\n"
                f"4. Commit with [CODE] prefix when tests pass\n"
                f"5. Do NOT mark tasks as complete - only the reviewer can approve"
            )
            
            # Inject context into the coder message
            contextualized_coder_message = self._context_registry.build_contextualized_message(
                coder_message,
                agent_name="coder",
            )
            
            # Re-run the workflow with the coder receiving the feedback
            result = await self._workflow.run(
                message=contextualized_coder_message,
                checkpoint_storage=self._checkpoint_storage,
            )
            
            # Check for more request_info events
            request_info_events = result.get_request_info_events()
            while request_info_events:
                logger.info(f"Handling {len(request_info_events)} request_info event(s)")
                
                await self._save_checkpoint(
                    self._workflow,
                    iteration=iteration,
                    metadata={"phase": self._phase, "type": "pre_request_info_response"}
                )
                
                responses = await self._handle_request_info_and_get_responses(result)
                
                if not responses:
                    break
                
                result = await self._workflow.run(
                    responses=responses,
                    checkpoint_storage=self._checkpoint_storage,
                )
                request_info_events = result.get_request_info_events()
            
            # Check the new verdict
            final_verdict = self._gate_manager.state.last_reviewer_verdict
            
            # Save checkpoint
            await self._save_checkpoint(
                self._workflow,
                iteration=iteration,
                metadata={"phase": self._phase, "type": "changes_requested_iteration"}
            )
        
        # Update final phase based on reviewer verdict
        if final_verdict == GateDecision.APPROVED:
            self._update_phase(PipelinePhase.DELIVERY_COMPLETE)
        elif final_verdict == GateDecision.CHANGES_REQUESTED:
            self._update_phase(PipelinePhase.REVIEW_CHANGES_REQUESTED)
        else:
            self._update_phase(PipelinePhase.REVIEW_REJECTED)

        self._log.log_pipeline_end(
            final_verdict=final_verdict.value if final_verdict else None
        )
        return result
    
    async def run_with_manual_gates(
        self,
        feature_request: str,
        gate_responses: dict[GateType, GateDecision],
    ) -> WorkflowRunResult:
        """
        Run the pipeline with manually provided gate responses.
        
        This is useful for testing or when the human operator has already
        reviewed the gate requests out-of-band.
        
        Args:
            feature_request: The feature request to implement.
            gate_responses: Dictionary mapping gates to their decisions.
            
        Returns:
            WorkflowRunResult containing all events.
        """
        # Pre-approve gates based on provided responses
        for gate_type, decision in gate_responses.items():
            if decision != GateDecision.PENDING:
                request_id = f"manual_{gate_type.value}_{uuid.uuid4().hex[:8]}"
                self._gate_manager.create_request(
                    gate_type=gate_type,
                    request_id=request_id,
                    data={},
                    description=f"Manual {gate_type.value}",
                )
                self._gate_manager.respond(request_id, decision)
        
        return await self.run(feature_request)
    
    def get_state(self) -> dict:
        """Get current pipeline state."""
        return {
            "phase": self._phase,
            "gate_state": {
                "feature_request_approved": self._gate_manager.state.feature_request_approved.value,
                "spec_approved": self._gate_manager.state.spec_approved.value,
                "rejection_escalation": self._gate_manager.state.rejection_escalation.value,
                "final_delivery_approved": self._gate_manager.state.final_delivery_approved.value,
            },
            "current_checkpoint_id": self._current_checkpoint_id,
            "workflow_name": self._workflow_name,
        }


def create_pipeline(
    checkpoint_storage: Optional[CheckpointStorage] = None,
    context_registry: Optional[ContextProviderRegistry] = None,
    enable_gates: Optional[dict[str, bool]] = None,
    workflow_name: str = "vsc_pipeline",
) -> VSCPipeline:
    """
    Create a new VSC Pipeline instance.
    
    Args:
        checkpoint_storage: Optional checkpoint storage.
        context_registry: Optional context provider registry.
        enable_gates: Optional dict to enable/disable specific gates.
        workflow_name: Name for this workflow.
        
    Returns:
        A new VSCPipeline instance.
    """
    enable_gates = enable_gates or {}
    
    return VSCPipeline(
        checkpoint_storage=checkpoint_storage,
        context_registry=context_registry,
        enable_gate_1=enable_gates.get("gate_1", True),
        enable_gate_2=enable_gates.get("gate_2", True),
        enable_gate_3=enable_gates.get("gate_3", True),
        enable_gate_4=enable_gates.get("gate_4", True),
        workflow_name=workflow_name,
    )
