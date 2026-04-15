"""
VSC Observability Layer - Structured JSON Logging

Provides comprehensive structured logging for:
- Tool calls with args and results
- Agent handoffs
- Approval gate events
- Pipeline state transitions
- Log rotation (max file size, max retention)

All logs are emitted as JSON to both stdout and file (.vsc/logs/).
"""

import json
import logging
import os
import sys
import threading
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass, field, asdict
from datetime import datetime, timezone
from enum import Enum
from pathlib import Path
from typing import Any, Optional
from uuid import uuid4

from vsc_config import LOGS_DIR


# =============================================================================
# Log Event Types
# =============================================================================

class LogEventType(str, Enum):
    """Types of log events in VSC."""
    # Tool events
    TOOL_CALL = "tool_call"
    TOOL_RESULT = "tool_result"
    TOOL_ERROR = "tool_error"

    # Agent events
    AGENT_HANDOVER = "agent_handover"
    AGENT_START = "agent_start"
    AGENT_END = "agent_end"
    AGENT_MESSAGE = "agent_message"

    # Gate events
    GATE_REQUEST = "gate_request"
    GATE_RESPONSE = "gate_response"
    GATE_ESCALATION = "gate_escalation"

    # Pipeline events
    PIPELINE_START = "pipeline_start"
    PIPELINE_END = "pipeline_end"
    PIPELINE_PHASE_CHANGE = "pipeline_phase_change"
    PIPELINE_ERROR = "pipeline_error"

    # Checkpoint events
    CHECKPOINT_SAVE = "checkpoint_save"
    CHECKPOINT_RESTORE = "checkpoint_restore"

    # Workflow events
    WORKFLOW_START = "workflow_start"
    WORKFLOW_PAUSE = "workflow_pause"
    WORKFLOW_RESUME = "workflow_resume"
    WORKFLOW_END = "workflow_end"

    # General
    INFO = "info"
    WARNING = "warning"
    ERROR = "error"
    DEBUG = "debug"


# =============================================================================
# Log Event Dataclasses
# =============================================================================

@dataclass
class LogEvent:
    """Base log event structure."""
    event_id: str = field(default_factory=lambda: uuid4().hex[:12])
    timestamp: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    event_type: LogEventType = LogEventType.INFO
    component: str = ""
    message: str = ""
    workflow_name: Optional[str] = None
    phase: Optional[str] = None
    data: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        """Convert to dictionary, excluding None values."""
        result = asdict(self)
        return {k: v for k, v in result.items() if v is not None}

    def to_json(self) -> str:
        """Serialize to JSON string."""
        return json.dumps(self.to_dict(), default=str)


@dataclass
class ToolCallEvent(LogEvent):
    """Event for a tool call."""
    tool_name: str = ""
    tool_args: dict = field(default_factory=dict)
    event_type: LogEventType = LogEventType.TOOL_CALL


@dataclass
class ToolResultEvent(LogEvent):
    """Event for a tool result."""
    tool_name: str = ""
    tool_args: dict = field(default_factory=dict)
    result: Any = None
    success: bool = True
    event_type: LogEventType = LogEventType.TOOL_RESULT


@dataclass
class AgentHandoverEvent(LogEvent):
    """Event for an agent handover."""
    from_agent: str = ""
    to_agent: str = ""
    handover_reason: str = ""
    event_type: LogEventType = LogEventType.AGENT_HANDOVER


@dataclass
class GateEvent(LogEvent):
    """Event for a gate action."""
    gate_type: str = ""
    gate_request_id: str = ""
    gate_decision: str = ""
    event_type: LogEventType = LogEventType.GATE_REQUEST


@dataclass
class PhaseChangeEvent(LogEvent):
    """Event for pipeline phase change."""
    from_phase: str = ""
    to_phase: str = ""
    event_type: LogEventType = LogEventType.PIPELINE_PHASE_CHANGE


# =============================================================================
# Log Rotation Handler
# =============================================================================

class RotatingFileHandler(logging.Handler):
    """
    Custom rotating file handler with size-based and retention-based rotation.

    - Rotates when file exceeds max_bytes
    - Keeps up to max_backups files
    - Cleans up files older than max_age_days
    """

    def __init__(
        self,
        filename: str,
        max_bytes: int = 10 * 1024 * 1024,  # 10MB default
        max_backups: int = 10,
        max_age_days: int = 7,
        backup_dir: Optional[Path] = None,
    ):
        """
        Initialize the rotating handler.

        Args:
            filename: Base filename for log files.
            max_bytes: Maximum size of each log file before rotation.
            max_backups: Number of backup files to keep.
            max_age_days: Maximum age of backup files in days.
            backup_dir: Directory for backup files (default: same as filename).
        """
        super().__init__()
        self._filename = Path(filename)
        self._max_bytes = max_bytes
        self._max_backups = max_backups
        self._max_age_days = max_age_days
        self._backup_dir = backup_dir or self._filename.parent
        self._lock = threading.Lock()

        # Ensure backup directory exists
        self._backup_dir.mkdir(parents=True, exist_ok=True)

    def emit(self, record: logging.LogRecord) -> None:
        """Emit a log record with rotation."""
        try:
            msg = self.format(record)
            with self._lock:
                self._write_with_rotation(msg)
                self._cleanup_old_backups()
        except Exception:
            self.handleError(record)

    def _write_with_rotation(self, msg: str) -> None:
        """Write message to file, rotating if necessary."""
        log_file = self._filename

        # Check if rotation is needed
        if log_file.exists():
            file_size = log_file.stat().st_size
            if file_size >= self._max_bytes:
                self._rotate()

        # Write the message
        with open(log_file, "a", encoding="utf-8") as f:
            f.write(msg + "\n")

    def _rotate(self) -> None:
        """Rotate log files."""
        # Remove oldest backup if we have too many
        self._remove_oldest_backup()

        # Shift existing backups
        for i in range(self._max_backups - 1, 0, -1):
            src = self._get_backup_path(i)
            dst = self._get_backup_path(i + 1)
            if src.exists():
                src.rename(dst)

        # Rename current to .1
        if self._filename.exists():
            self._filename.rename(self._get_backup_path(1))

    def _get_backup_path(self, num: int) -> Path:
        """Get the path for a backup number."""
        return self._backup_dir / f"{self._filename.stem}.{num}{self._filename.suffix}"

    def _remove_oldest_backup(self) -> None:
        """Remove the oldest backup file."""
        oldest = self._get_backup_path(self._max_backups)
        if oldest.exists():
            oldest.unlink()

    def _cleanup_old_backups(self) -> None:
        """Remove backups older than max_age_days."""
        cutoff = time.time() - (self._max_age_days * 24 * 60 * 60)

        for backup_path in self._backup_dir.glob(f"{self._filename.stem}.*{self._filename.suffix}"):
            if backup_path.stat().st_mtime < cutoff:
                try:
                    backup_path.unlink()
                except OSError:
                    pass


# =============================================================================
# Structured JSON Logger
# =============================================================================

class StructuredLogger:
    """
    VSC Structured JSON Logger.

    Outputs structured JSON log events to both stdout and file.
    All events include: event_id, timestamp, event_type, component, message,
    workflow_name, phase, and event-specific data.
    """

    def __init__(
        self,
        component: str,
        workflow_name: Optional[str] = None,
        log_to_file: bool = True,
        log_to_stdout: bool = True,
        log_dir: Path = LOGS_DIR,
        max_file_size: int = 10 * 1024 * 1024,  # 10MB
        max_backups: int = 10,
        max_age_days: int = 7,
    ):
        """
        Initialize the structured logger.

        Args:
            component: Name of the component using this logger.
            workflow_name: Optional workflow name for context.
            log_to_file: Whether to log to file.
            log_to_stdout: Whether to log to stdout.
            log_dir: Directory for log files.
            max_file_size: Max size of each log file before rotation.
            max_backups: Number of backup files to keep.
            max_age_days: Maximum age of backup files in days.
        """
        self._component = component
        self._workflow_name = workflow_name
        self._log_dir = log_dir
        self._current_phase: Optional[str] = None

        # Ensure log directory exists
        self._log_dir.mkdir(parents=True, exist_ok=True)

        # Setup handlers
        self._handlers: list[logging.Handler] = []

        if log_to_stdout:
            stdout_handler = logging.StreamHandler(sys.stdout)
            stdout_handler.setFormatter(logging.Formatter("%(message)s"))
            self._handlers.append(stdout_handler)

        if log_to_file:
            log_file = self._log_dir / f"vsc_{component}.log"
            file_handler = RotatingFileHandler(
                filename=str(log_file),
                max_bytes=max_file_size,
                max_backups=max_backups,
                max_age_days=max_age_days,
                backup_dir=log_dir,
            )
            file_handler.setFormatter(logging.Formatter("%(message)s"))
            self._handlers.append(file_handler)

        # Create logger instance
        self._logger = logging.getLogger(f"vsc.{component}")
        self._logger.setLevel(logging.DEBUG)
        self._logger.propagate = False

        # Clear existing handlers and add new ones
        self._logger.handlers.clear()
        for handler in self._handlers:
            self._logger.addHandler(handler)

    def _create_event(
        self,
        event_type: LogEventType,
        message: str,
        phase: Optional[str] = None,
        data: Optional[dict] = None,
        **kwargs,
    ) -> LogEvent:
        """Create a log event with common fields."""
        return LogEvent(
            event_type=event_type,
            component=self._component,
            message=message,
            workflow_name=self._workflow_name,
            phase=phase or self._current_phase,
            data=data or {},
            **kwargs,
        )

    def _log(self, event: LogEvent) -> None:
        """Emit a log event."""
        json_str = event.to_json()
        self._logger.debug(json_str)

    def set_phase(self, phase: str) -> None:
        """Set the current pipeline phase."""
        old_phase = self._current_phase
        self._current_phase = phase
        self._log(self._create_event(
            LogEventType.PIPELINE_PHASE_CHANGE,
            f"Phase changed: {old_phase} → {phase}",
            phase=phase,
            data={"from_phase": old_phase, "to_phase": phase},
        ))

    def set_workflow_name(self, workflow_name: str) -> None:
        """Set the workflow name for context."""
        self._workflow_name = workflow_name

    # -------------------------------------------------------------------------
    # Tool Logging
    # -------------------------------------------------------------------------

    def log_tool_call(
        self,
        tool_name: str,
        args: dict,
        phase: Optional[str] = None,
    ) -> str:
        """
        Log a tool call start.

        Args:
            tool_name: Name of the tool being called.
            args: Arguments passed to the tool.
            phase: Optional pipeline phase.

        Returns:
            Event ID for correlation with result.
        """
        event = ToolCallEvent(
            event_type=LogEventType.TOOL_CALL,
            component=self._component,
            message=f"Tool call: {tool_name}",
            workflow_name=self._workflow_name,
            phase=phase or self._current_phase,
            tool_name=tool_name,
            tool_args=args,
        )
        self._log(event)
        return event.event_id

    def log_tool_result(
        self,
        tool_name: str,
        args: dict,
        result: Any,
        success: bool = True,
        error: Optional[str] = None,
        event_id: Optional[str] = None,
    ) -> None:
        """
        Log a tool call result.

        Args:
            tool_name: Name of the tool that was called.
            args: Arguments that were passed.
            result: Result from the tool.
            success: Whether the call succeeded.
            error: Error message if failed.
            event_id: Event ID from the corresponding tool_call event.
        """
        # Truncate large results
        result_display = result
        if isinstance(result, str) and len(result) > 1000:
            result_display = result[:1000] + "... [truncated]"

        event = ToolResultEvent(
            event_type=LogEventType.TOOL_RESULT if success else LogEventType.TOOL_ERROR,
            component=self._component,
            message=f"Tool result: {tool_name} ({'success' if success else 'error'})",
            workflow_name=self._workflow_name,
            phase=self._current_phase,
            tool_name=tool_name,
            tool_args=args,
            result=result_display,
            success=success,
            data={"error": error} if error else {},
        )
        if event_id:
            event.event_id = event_id
        self._log(event)

    # -------------------------------------------------------------------------
    # Agent Logging
    # -------------------------------------------------------------------------

    def log_agent_start(
        self,
        agent_name: str,
        task: str,
    ) -> None:
        """Log that an agent has started working."""
        event = LogEvent(
            event_type=LogEventType.AGENT_START,
            component=self._component,
            message=f"Agent started: {agent_name}",
            workflow_name=self._workflow_name,
            phase=self._current_phase,
            data={"agent_name": agent_name, "task": task},
        )
        self._log(event)

    def log_agent_end(
        self,
        agent_name: str,
        output: Optional[str] = None,
    ) -> None:
        """Log that an agent has finished working."""
        event = LogEvent(
            event_type=LogEventType.AGENT_END,
            component=self._component,
            message=f"Agent ended: {agent_name}",
            workflow_name=self._workflow_name,
            phase=self._current_phase,
            data={"agent_name": agent_name, "output_preview": output[:200] if output else None},
        )
        self._log(event)

    def log_agent_handover(
        self,
        from_agent: str,
        to_agent: str,
        reason: str = "",
    ) -> None:
        """
        Log an agent handover.

        Args:
            from_agent: Agent handing over.
            to_agent: Agent receiving the work.
            reason: Reason for the handover.
        """
        event = AgentHandoverEvent(
            event_type=LogEventType.AGENT_HANDOVER,
            component=self._component,
            message=f"Handover: {from_agent} → {to_agent}",
            workflow_name=self._workflow_name,
            phase=self._current_phase,
            from_agent=from_agent,
            to_agent=to_agent,
            handover_reason=reason,
        )
        self._log(event)

    def log_agent_message(
        self,
        agent_name: str,
        message: str,
        direction: str = "sent",
    ) -> None:
        """
        Log an agent message.

        Args:
            agent_name: Name of the agent.
            message: Message content.
            direction: "sent" or "received".
        """
        event = LogEvent(
            event_type=LogEventType.AGENT_MESSAGE,
            component=self._component,
            message=f"Agent message ({direction}): {agent_name}",
            workflow_name=self._workflow_name,
            phase=self._current_phase,
            data={"agent_name": agent_name, "direction": direction, "message_preview": message[:500]},
        )
        self._log(event)

    # -------------------------------------------------------------------------
    # Gate Logging
    # -------------------------------------------------------------------------

    def log_gate_request(
        self,
        gate_type: str,
        request_id: str,
        description: str,
        data: Optional[dict] = None,
    ) -> None:
        """Log a gate request."""
        event = GateEvent(
            event_type=LogEventType.GATE_REQUEST,
            component=self._component,
            message=f"Gate request: {gate_type}",
            workflow_name=self._workflow_name,
            phase=self._current_phase,
            gate_type=gate_type,
            gate_request_id=request_id,
            data=data or {"description": description},
        )
        self._log(event)

    def log_gate_response(
        self,
        gate_type: str,
        request_id: str,
        decision: str,
        message: str = "",
    ) -> None:
        """Log a gate response/decision."""
        event = GateEvent(
            event_type=LogEventType.GATE_RESPONSE,
            component=self._component,
            message=f"Gate response: {gate_type} = {decision}",
            workflow_name=self._workflow_name,
            phase=self._current_phase,
            gate_type=gate_type,
            gate_request_id=request_id,
            gate_decision=decision,
            data={"message": message} if message else {},
        )
        self._log(event)

    def log_gate_escalation(
        self,
        gate_type: str,
        reason: str,
    ) -> None:
        """Log a gate escalation."""
        event = LogEvent(
            event_type=LogEventType.GATE_ESCALATION,
            component=self._component,
            message=f"Gate escalation: {gate_type}",
            workflow_name=self._workflow_name,
            phase=self._current_phase,
            data={"gate_type": gate_type, "reason": reason},
        )
        self._log(event)

    # -------------------------------------------------------------------------
    # Pipeline Logging
    # -------------------------------------------------------------------------

    def log_pipeline_start(
        self,
        feature_request: str,
    ) -> None:
        """Log pipeline start."""
        event = LogEvent(
            event_type=LogEventType.PIPELINE_START,
            component=self._component,
            message="Pipeline started",
            workflow_name=self._workflow_name,
            phase=self._current_phase,
            data={"feature_request_preview": feature_request[:200]},
        )
        self._log(event)

    def log_pipeline_end(
        self,
        final_verdict: Optional[str] = None,
    ) -> None:
        """Log pipeline end."""
        event = LogEvent(
            event_type=LogEventType.PIPELINE_END,
            component=self._component,
            message="Pipeline ended",
            workflow_name=self._workflow_name,
            phase=self._current_phase,
            data={"final_verdict": final_verdict} if final_verdict else {},
        )
        self._log(event)

    def log_pipeline_error(
        self,
        error: str,
        phase: Optional[str] = None,
    ) -> None:
        """Log a pipeline error."""
        event = LogEvent(
            event_type=LogEventType.PIPELINE_ERROR,
            component=self._component,
            message=f"Pipeline error: {error}",
            workflow_name=self._workflow_name,
            phase=phase or self._current_phase,
            data={"error": error},
        )
        self._log(event)

    # -------------------------------------------------------------------------
    # Checkpoint Logging
    # -------------------------------------------------------------------------

    def log_checkpoint_save(
        self,
        checkpoint_id: str,
        iteration: int,
    ) -> None:
        """Log checkpoint save."""
        event = LogEvent(
            event_type=LogEventType.CHECKPOINT_SAVE,
            component=self._component,
            message=f"Checkpoint saved: {checkpoint_id}",
            workflow_name=self._workflow_name,
            phase=self._current_phase,
            data={"checkpoint_id": checkpoint_id, "iteration": iteration},
        )
        self._log(event)

    def log_checkpoint_restore(
        self,
        checkpoint_id: str,
    ) -> None:
        """Log checkpoint restore."""
        event = LogEvent(
            event_type=LogEventType.CHECKPOINT_RESTORE,
            component=self._component,
            message=f"Checkpoint restored: {checkpoint_id}",
            workflow_name=self._workflow_name,
            phase=self._current_phase,
            data={"checkpoint_id": checkpoint_id},
        )
        self._log(event)

    # -------------------------------------------------------------------------
    # Workflow Logging
    # -------------------------------------------------------------------------

    def log_workflow_start(self) -> None:
        """Log workflow start."""
        event = LogEvent(
            event_type=LogEventType.WORKFLOW_START,
            component=self._component,
            message="Workflow started",
            workflow_name=self._workflow_name,
            phase=self._current_phase,
        )
        self._log(event)

    def log_workflow_pause(self, reason: str = "") -> None:
        """Log workflow pause."""
        event = LogEvent(
            event_type=LogEventType.WORKFLOW_PAUSE,
            component=self._component,
            message=f"Workflow paused: {reason}" if reason else "Workflow paused",
            workflow_name=self._workflow_name,
            phase=self._current_phase,
            data={"reason": reason} if reason else {},
        )
        self._log(event)

    def log_workflow_resume(self) -> None:
        """Log workflow resume."""
        event = LogEvent(
            event_type=LogEventType.WORKFLOW_RESUME,
            component=self._component,
            message="Workflow resumed",
            workflow_name=self._workflow_name,
            phase=self._current_phase,
        )
        self._log(event)

    def log_workflow_end(self) -> None:
        """Log workflow end."""
        event = LogEvent(
            event_type=LogEventType.WORKFLOW_END,
            component=self._component,
            message="Workflow ended",
            workflow_name=self._workflow_name,
            phase=self._current_phase,
        )
        self._log(event)

    # -------------------------------------------------------------------------
    # Generic Logging
    # -------------------------------------------------------------------------

    def info(self, message: str, **kwargs) -> None:
        """Log an info message."""
        self._log(self._create_event(LogEventType.INFO, message, **kwargs))

    def warning(self, message: str, **kwargs) -> None:
        """Log a warning message."""
        self._log(self._create_event(LogEventType.WARNING, message, **kwargs))

    def error(self, message: str, **kwargs) -> None:
        """Log an error message."""
        self._log(self._create_event(LogEventType.ERROR, message, **kwargs))

    def debug(self, message: str, **kwargs) -> None:
        """Log a debug message."""
        self._log(self._create_event(LogEventType.DEBUG, message, **kwargs))


# =============================================================================
# Global Logger Instance
# =============================================================================

_global_logger: Optional[StructuredLogger] = None
_global_lock = threading.Lock()


def get_logger(
    component: str = "vsc",
    workflow_name: Optional[str] = None,
) -> StructuredLogger:
    """
    Get or create the global structured logger instance.

    Args:
        component: Component name for the logger.
        workflow_name: Optional workflow name for context.

    Returns:
        The global StructuredLogger instance.
    """
    global _global_logger

    with _global_lock:
        if _global_logger is None:
            _global_logger = StructuredLogger(
                component=component,
                workflow_name=workflow_name,
            )
        return _global_logger


def set_global_logger(logger: StructuredLogger) -> None:
    """
    Set the global logger instance.

    Args:
        logger: The StructuredLogger to use globally.
    """
    global _global_logger
    _global_logger = logger


def reset_global_logger() -> None:
    """Reset the global logger instance."""
    global _global_logger
    _global_logger = None


# =============================================================================
# Tool Call Decorator
# =============================================================================

def logged_tool(tool_func):
    """
    Decorator to automatically log tool calls.

    Usage:
        @logged_tool
        def my_tool(arg1, arg2):
            return do_something(arg1, arg2)

    The decorator logs:
    - Tool call start with arguments
    - Tool result or error
    """
    import functools

    @functools.wraps(tool_func)
    def wrapper(*args, **kwargs):
        tool_name = tool_func.__name__
        logger = get_logger("tools")

        # Convert args to dict for logging
        import inspect
        sig = inspect.signature(tool_func)
        arg_names = list(sig.parameters.keys())
        args_dict = dict(zip(arg_names, args))
        args_dict.update(kwargs)

        # Log tool call
        event_id = logger.log_tool_call(tool_name, args_dict)

        try:
            result = tool_func(*args, **kwargs)
            logger.log_tool_result(tool_name, args_dict, result, success=True, event_id=event_id)
            return result
        except Exception as e:
            logger.log_tool_result(tool_name, args_dict, str(e), success=False, error=str(e), event_id=event_id)
            raise

    return wrapper


# =============================================================================
# Factory Functions
# =============================================================================

def create_logger(
    component: str,
    workflow_name: Optional[str] = None,
) -> StructuredLogger:
    """
    Create a new StructuredLogger instance.

    Args:
        component: Name of the component.
        workflow_name: Optional workflow name.

    Returns:
        A new StructuredLogger instance.
    """
    return StructuredLogger(
        component=component,
        workflow_name=workflow_name,
    )


def create_pipeline_logger(workflow_name: str = "vsc_pipeline") -> StructuredLogger:
    """
    Create a logger for pipeline operations.

    Args:
        workflow_name: Name of the workflow.

    Returns:
        A StructuredLogger configured for pipeline logging.
    """
    return create_logger("pipeline", workflow_name)


def create_agent_logger(agent_name: str, workflow_name: Optional[str] = None) -> StructuredLogger:
    """
    Create a logger for an agent.

    Args:
        agent_name: Name of the agent.
        workflow_name: Optional workflow name.

    Returns:
        A StructuredLogger configured for agent logging.
    """
    return create_logger(f"agent_{agent_name}", workflow_name)


def create_tools_logger() -> StructuredLogger:
    """
    Create a logger for tool operations.

    Returns:
        A StructuredLogger configured for tool logging.
    """
    return create_logger("tools")
