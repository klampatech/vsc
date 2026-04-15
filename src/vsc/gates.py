"""
VSC Gate Definitions

Human-in-the-Loop (HITL) gate definitions for the VSC pipeline.
Each gate requires human approval before the pipeline can proceed.

Gates:
- Gate 1: Feature Request Approval (before Architect starts)
- Gate 2: SPEC.md Approval (after Architect completes)
- Gate 3: Rejection Escalation (when Reviewer issues REJECTED)
- Gate 4: Final Delivery Approval (after all tests pass)
"""

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Optional

from agent_framework._workflows._events import WorkflowEvent

from vsc.observability import create_logger, LogEventType


class GateType(Enum):
    """Types of gates in the VSC pipeline."""
    FEATURE_REQUEST = "feature_request"       # Gate 1
    SPEC_APPROVAL = "spec_approval"             # Gate 2
    REJECTION_ESCALATION = "rejection_escalation"  # Gate 3
    FINAL_DELIVERY = "final_delivery"          # Gate 4


class GateDecision(Enum):
    """Possible decisions at each gate."""
    APPROVED = "approved"
    REJECTED = "rejected"
    CHANGES_REQUESTED = "changes_requested"
    PENDING = "pending"


@dataclass
class GateRequest:
    """A request for human decision at a gate."""
    gate_type: GateType
    request_id: str
    data: Any
    description: str
    timestamp: str
    agent_name: Optional[str] = None
    metadata: dict = field(default_factory=dict)


@dataclass
class GateResponse:
    """A human's response to a gate request."""
    gate_type: GateType
    request_id: str
    decision: GateDecision
    message: str = ""
    feedback: Optional[str] = None
    timestamp: Optional[str] = None


@dataclass
class GateState:
    """Current state of all gates in a pipeline run."""
    feature_request_approved: GateDecision = GateDecision.PENDING
    spec_approved: GateDecision = GateDecision.PENDING
    rejection_escalation: GateDecision = GateDecision.PENDING
    final_delivery_approved: GateDecision = GateDecision.PENDING
    
    # Track which gates have been requested
    feature_request_requested: bool = False
    spec_requested: bool = False
    rejection_escalation_requested: bool = False
    final_delivery_requested: bool = False
    
    # Track current phase
    current_phase: str = "IDLE"
    
    # Reviewer verdict tracking
    last_reviewer_verdict: Optional[GateDecision] = None
    last_reviewer_feedback: Optional[str] = None


class GateManager:
    """
    Manages gate requests and responses for the VSC pipeline.
    
    This class handles:
    - Creating gate requests
    - Validating gate responses
    - Tracking gate state
    - Determining if pipeline should proceed
    """
    
    def __init__(self):
        self._state = GateState()
        self._pending_requests: dict[str, GateRequest] = {}
        self._responses: dict[str, GateResponse] = {}
        self._log = create_logger("gates")
    
    @property
    def state(self) -> GateState:
        """Get current gate state."""
        return self._state
    
    def reset(self) -> None:
        """Reset gate state for a new pipeline run."""
        self._state = GateState()
        self._pending_requests.clear()
        self._responses.clear()
    
    def create_request(
        self,
        gate_type: GateType,
        request_id: str,
        data: Any,
        description: str,
        agent_name: Optional[str] = None,
    ) -> GateRequest:
        """Create a new gate request."""
        from datetime import datetime, timezone
        
        request = GateRequest(
            gate_type=gate_type,
            request_id=request_id,
            data=data,
            description=description,
            timestamp=datetime.now(timezone.utc).isoformat(),
            agent_name=agent_name,
        )
        
        self._pending_requests[request_id] = request

        # Mark gate as requested
        self._mark_gate_requested(gate_type)

        # Log gate request
        self._log.log_gate_request(
            gate_type=gate_type.value,
            request_id=request_id,
            description=description,
            data={"agent_name": agent_name, "gate_type": gate_type.value},
        )

        return request
    
    def _mark_gate_requested(self, gate_type: GateType) -> None:
        """Mark a gate as having been requested."""
        if gate_type == GateType.FEATURE_REQUEST:
            self._state.feature_request_requested = True
        elif gate_type == GateType.SPEC_APPROVAL:
            self._state.spec_requested = True
        elif gate_type == GateType.REJECTION_ESCALATION:
            self._state.rejection_escalation_requested = True
        elif gate_type == GateType.FINAL_DELIVERY:
            self._state.final_delivery_requested = True
    
    def respond(
        self,
        request_id: str,
        decision: GateDecision,
        message: str = "",
        feedback: Optional[str] = None,
    ) -> GateResponse:
        """Submit a response to a gate request."""
        from datetime import datetime, timezone
        
        if request_id not in self._pending_requests:
            raise ValueError(f"Unknown request_id: {request_id}")
        
        request = self._pending_requests[request_id]
        
        response = GateResponse(
            gate_type=request.gate_type,
            request_id=request_id,
            decision=decision,
            message=message,
            feedback=feedback,
            timestamp=datetime.now(timezone.utc).isoformat(),
        )
        
        self._responses[request_id] = response
        del self._pending_requests[request_id]
        
        # Update gate state
        self._update_state(request.gate_type, decision)
        
        # Store reviewer feedback in state for CHANGES_REQUESTED verdicts
        if decision == GateDecision.CHANGES_REQUESTED and feedback:
            self._state.last_reviewer_feedback = feedback
        if decision in (GateDecision.APPROVED, GateDecision.CHANGES_REQUESTED, GateDecision.REJECTED):
            self._state.last_reviewer_verdict = decision

        # Log gate response
        self._log.log_gate_response(
            gate_type=request.gate_type.value,
            request_id=request_id,
            decision=decision.value,
            message=message,
        )

        return response
    
    def _update_state(self, gate_type: GateType, decision: GateDecision) -> None:
        """Update internal state based on gate decision."""
        if gate_type == GateType.FEATURE_REQUEST:
            self._state.feature_request_approved = decision
        elif gate_type == GateType.SPEC_APPROVAL:
            self._state.spec_approved = decision
        elif gate_type == GateType.REJECTION_ESCALATION:
            self._state.rejection_escalation = decision
        elif gate_type == GateType.FINAL_DELIVERY:
            self._state.final_delivery_approved = decision
    
    def can_proceed(self, gate_type: GateType) -> bool:
        """Check if pipeline can proceed past a given gate."""
        decision = self.get_decision(gate_type)
        return decision == GateDecision.APPROVED
    
    def get_decision(self, gate_type: GateType) -> GateDecision:
        """Get the current decision for a gate."""
        if gate_type == GateType.FEATURE_REQUEST:
            return self._state.feature_request_approved
        elif gate_type == GateType.SPEC_APPROVAL:
            return self._state.spec_approved
        elif gate_type == GateType.REJECTION_ESCALATION:
            return self._state.rejection_escalation
        elif gate_type == GateType.FINAL_DELIVERY:
            return self._state.final_delivery_approved
        return GateDecision.PENDING
    
    def is_pending(self, gate_type: GateType) -> bool:
        """Check if a gate is pending human decision."""
        if gate_type == GateType.FEATURE_REQUEST:
            return (self._state.feature_request_requested and 
                    self._state.feature_request_approved == GateDecision.PENDING)
        elif gate_type == GateType.SPEC_APPROVAL:
            return (self._state.spec_requested and 
                    self._state.spec_approved == GateDecision.PENDING)
        elif gate_type == GateType.REJECTION_ESCALATION:
            return (self._state.rejection_escalation_requested and 
                    self._state.rejection_escalation == GateDecision.PENDING)
        elif gate_type == GateType.FINAL_DELIVERY:
            return (self._state.final_delivery_requested and 
                    self._state.final_delivery_approved == GateDecision.PENDING)
        return False
    
    def get_pending_requests(self) -> list[GateRequest]:
        """Get all pending gate requests."""
        return list(self._pending_requests.values())
    
    def get_response(self, request_id: str) -> Optional[GateResponse]:
        """Get a response for a request ID."""
        return self._responses.get(request_id)
    
    def parse_reviewer_verdict(self, message: str) -> tuple[GateDecision, Optional[str]]:
        """
        Parse a reviewer message to extract verdict and feedback.
        
        Expected formats:
        - APPROVED: The implementation meets all acceptance criteria.
        - CHANGES_REQUESTED: [specific feedback]
        - REJECTED: [reason]
        """
        message_upper = message.upper().strip()
        
        if message_upper.startswith("APPROVED:"):
            return GateDecision.APPROVED, message[len("APPROVED:"):].strip()
        elif message_upper.startswith("APPROVED"):
            return GateDecision.APPROVED, None
        elif message_upper.startswith("CHANGES_REQUESTED:"):
            feedback = message[len("CHANGES_REQUESTED:"):].strip()
            return GateDecision.CHANGES_REQUESTED, feedback
        elif message_upper.startswith("CHANGES_REQUESTED"):
            return GateDecision.CHANGES_REQUESTED, None
        elif message_upper.startswith("REJECTED:"):
            reason = message[len("REJECTED:"):].strip()
            return GateDecision.REJECTED, reason
        elif message_upper.startswith("REJECTED"):
            return GateDecision.REJECTED, None
        
        # Default to CHANGES_REQUESTED if can't parse
        return GateDecision.CHANGES_REQUESTED, f"Could not parse verdict from message: {message[:100]}"


def create_gate_manager() -> GateManager:
    """Create a new GateManager instance."""
    return GateManager()
