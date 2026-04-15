"""
VSC Checkpoint Manager

Manages workflow checkpoints at superstep boundaries.
Enables workflow state persistence and resumption after interruptions.
"""

import logging
from pathlib import Path
from typing import Optional

from agent_framework._workflows._checkpoint import (
    CheckpointStorage,
    FileCheckpointStorage,
    WorkflowCheckpoint,
    CheckpointID,
)

from vsc_config import CHECKPOINTS_DIR


logger = logging.getLogger(__name__)


class CheckpointManager:
    """
    Manages checkpoints for VSC workflows.
    
    Responsibilities:
    - Configure checkpoint storage
    - Save checkpoints at superstep boundaries
    - Restore workflows from checkpoints
    - Track checkpoint history
    """
    
    def __init__(
        self,
        storage_path: Optional[Path] = None,
        checkpoint_storage: Optional[CheckpointStorage] = None,
    ):
        """
        Initialize the CheckpointManager.
        
        Args:
            storage_path: Directory path for FileCheckpointStorage.
                         Defaults to CHECKPOINTS_DIR from vsc_config.
            checkpoint_storage: Optional pre-configured CheckpointStorage.
                               If provided, storage_path is ignored.
        """
        if checkpoint_storage is not None:
            self._storage = checkpoint_storage
        elif storage_path is not None:
            storage_path.mkdir(parents=True, exist_ok=True)
            self._storage = FileCheckpointStorage(storage_path)
        else:
            CHECKPOINTS_DIR.mkdir(parents=True, exist_ok=True)
            self._storage = FileCheckpointStorage(CHECKPOINTS_DIR)
        
        self._workflow_name: Optional[str] = None
        self._checkpoint_history: list[CheckpointID] = []
    
    @property
    def storage(self) -> CheckpointStorage:
        """Get the underlying checkpoint storage."""
        return self._storage
    
    def set_workflow_name(self, name: str) -> None:
        """Set the workflow name for checkpointing."""
        self._workflow_name = name
        logger.info(f"CheckpointManager workflow name set to: {name}")
    
    @property
    def workflow_name(self) -> Optional[str]:
        """Get the current workflow name."""
        return self._workflow_name
    
    async def save_checkpoint(
        self,
        checkpoint: WorkflowCheckpoint,
    ) -> CheckpointID:
        """
        Save a workflow checkpoint.
        
        Args:
            checkpoint: The WorkflowCheckpoint to save.
            
        Returns:
            The checkpoint ID.
        """
        if self._workflow_name and checkpoint.workflow_name != self._workflow_name:
            # Update checkpoint workflow name to match our tracking
            checkpoint = WorkflowCheckpoint(
                workflow_name=self._workflow_name,
                graph_signature_hash=checkpoint.graph_signature_hash,
                checkpoint_id=checkpoint.checkpoint_id,
                previous_checkpoint_id=checkpoint.previous_checkpoint_id,
                timestamp=checkpoint.timestamp,
                messages=checkpoint.messages,
                state=checkpoint.state,
                pending_request_info_events=checkpoint.pending_request_info_events,
                iteration_count=checkpoint.iteration_count,
                metadata=checkpoint.metadata,
                version=checkpoint.version,
            )
        
        checkpoint_id = await self._storage.save(checkpoint)
        self._checkpoint_history.append(checkpoint_id)
        
        logger.info(
            f"Saved checkpoint {checkpoint_id} for workflow '{checkpoint.workflow_name}' "
            f"(iteration {checkpoint.iteration_count})"
        )
        
        return checkpoint_id
    
    async def get_latest_checkpoint(
        self,
        workflow_name: Optional[str] = None,
    ) -> Optional[WorkflowCheckpoint]:
        """
        Get the latest checkpoint for a workflow.
        
        Args:
            workflow_name: Name of the workflow. Uses default if not provided.
            
        Returns:
            The latest WorkflowCheckpoint or None if no checkpoints exist.
        """
        name = workflow_name or self._workflow_name
        if not name:
            logger.warning("No workflow name set for getting latest checkpoint")
            return None
        
        return await self._storage.get_latest(workflow_name=name)
    
    async def restore_from_checkpoint(
        self,
        checkpoint_id: CheckpointID,
    ) -> WorkflowCheckpoint:
        """
        Restore a workflow from a checkpoint.
        
        Args:
            checkpoint_id: ID of the checkpoint to restore.
            
        Returns:
            The restored WorkflowCheckpoint.
        """
        checkpoint = await self._storage.load(checkpoint_id)
        
        logger.info(
            f"Restored workflow '{checkpoint.workflow_name}' "
            f"from checkpoint {checkpoint_id} (iteration {checkpoint.iteration_count})"
        )
        
        return checkpoint
    
    async def list_checkpoints(
        self,
        workflow_name: Optional[str] = None,
    ) -> list[WorkflowCheckpoint]:
        """
        List all checkpoints for a workflow.
        
        Args:
            workflow_name: Name of the workflow. Uses default if not provided.
            
        Returns:
            List of WorkflowCheckpoint objects.
        """
        name = workflow_name or self._workflow_name
        if not name:
            logger.warning("No workflow name set for listing checkpoints")
            return []
        
        return await self._storage.list_checkpoints(workflow_name=name)
    
    async def delete_checkpoint(
        self,
        checkpoint_id: CheckpointID,
    ) -> bool:
        """
        Delete a checkpoint.
        
        Args:
            checkpoint_id: ID of the checkpoint to delete.
            
        Returns:
            True if deleted, False if not found.
        """
        result = await self._storage.delete(checkpoint_id)
        if result:
            logger.info(f"Deleted checkpoint {checkpoint_id}")
            if checkpoint_id in self._checkpoint_history:
                self._checkpoint_history.remove(checkpoint_id)
        return result
    
    def get_checkpoint_history(self) -> list[CheckpointID]:
        """
        Get the history of checkpoint IDs saved in this session.
        
        Returns:
            List of checkpoint IDs in order of creation.
        """
        return list(self._checkpoint_history)


def create_checkpoint_manager(
    storage_path: Optional[Path] = None,
) -> CheckpointManager:
    """
    Create a new CheckpointManager.
    
    Args:
        storage_path: Optional directory path for checkpoint storage.
        
    Returns:
        A new CheckpointManager instance.
    """
    return CheckpointManager(storage_path=storage_path)
