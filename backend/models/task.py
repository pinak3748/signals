"""
Task Model

Represents a task created from a signal for Kanban board management.
Tasks are created when a signal's status is set to 'to_do'.
"""

import json
import uuid
from datetime import datetime
from typing import Optional, List, Dict, Any
from dataclasses import dataclass, asdict

from utils.logger import get_logger

logger = get_logger("models.task")


@dataclass
class Task:
    """
    A task entity for Kanban board management.
    
    Tasks are created from signals when the user sets status to 'to_do'.
    They have a minimal structure for easy Kanban integration.
    """
    
    # Identification
    task_id: str  # Unique identifier
    
    # Task content
    title: str  # Task title (extracted from signal)
    description: str  # Task description (from signal's aggregated_text)
    
    # Priority
    priority: str = "medium"  # "urgent", "high", "medium", "low"
    
    # Status/State for Kanban board
    status: str = "backlog"  # "backlog", "in_progress", "done"
    
    # Progress (0-100)
    progress: int = 0  # 0-100
    
    # Link to source signal
    signal_id: str = ""  # Reference to the originating signal
    
    # Timing
    created_at: str = ""  # When task was created
    updated_at: str = ""  # When task was last updated
    
    # Assignment
    assignee_id: Optional[str] = None  # User ID of assignee
    assignee_name: Optional[str] = None  # Display name of assignee
    
    # Project name for filtering
    project_name: Optional[str] = None
    
    # Counts for UI display
    attachments_count: int = 0
    comments_count: int = 0
    
    @classmethod
    def from_signal(
        cls,
        signal_id: str,
        title: str,
        description: str,
        priority: str = "medium",
        project_name: Optional[str] = None,
    ) -> "Task":
        """
        Create a Task from a signal.
        
        Args:
            signal_id: The source signal's ID
            title: Task title
            description: Task description
            priority: Task priority level
            project_name: Optional project name
            
        Returns:
            Task object
        """
        now = datetime.utcnow().isoformat()
        
        return cls(
            task_id=str(uuid.uuid4()),
            title=title,
            description=description,
            priority=priority,
            status="backlog",
            progress=0,
            assignee_id=None,
            assignee_name=None,
            signal_id=signal_id,
            project_name=project_name,
            attachments_count=0,
            comments_count=0,
            created_at=now,
            updated_at=now,
        )
    
    @classmethod
    def create(
        cls,
        title: str,
        description: str,
        priority: str = "medium",
        signal_id: Optional[str] = None,
        project_name: Optional[str] = None,
    ) -> "Task":
        """
        Create a new Task manually (without a signal).
        
        Args:
            title: Task title
            description: Task description
            priority: Task priority level
            signal_id: Optional link to a signal
            project_name: Optional project name
            
        Returns:
            Task object
        """
        now = datetime.utcnow().isoformat()
        
        return cls(
            task_id=str(uuid.uuid4()),
            title=title,
            description=description,
            priority=priority,
            status="backlog",
            progress=0,
            assignee_id=None,
            assignee_name=None,
            signal_id=signal_id or "",
            project_name=project_name,
            attachments_count=0,
            comments_count=0,
            created_at=now,
            updated_at=now,
        )
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert task to dictionary."""
        return asdict(self)
    
    def to_json(self) -> str:
        """Convert task to JSON string."""
        try:
            task_dict = self.to_dict()
            json_str = json.dumps(task_dict, ensure_ascii=False, default=str)
            return json_str
        except Exception as e:
            logger.error(f"Error serializing task {self.task_id} to JSON: {e}")
            raise
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Task":
        """
        Create Task from dictionary.
        
        Args:
            data: Dictionary with task fields
            
        Returns:
            Task object
        """
        # Ensure all required fields are present
        task_fields = {
            'task_id', 'title', 'description', 'priority', 'status', 'progress',
            'assignee_id', 'assignee_name', 'signal_id', 'project_name',
            'attachments_count', 'comments_count', 'created_at', 'updated_at'
        }
        
        # Filter to only include valid fields
        filtered_data = {k: v for k, v in data.items() if k in task_fields}
        
        # Set defaults for missing optional fields
        if 'priority' not in filtered_data:
            filtered_data['priority'] = 'medium'
        if 'status' not in filtered_data:
            filtered_data['status'] = 'backlog'
        if 'progress' not in filtered_data:
            filtered_data['progress'] = 0
        if 'signal_id' not in filtered_data:
            filtered_data['signal_id'] = ''
        if 'attachments_count' not in filtered_data:
            filtered_data['attachments_count'] = 0
        if 'comments_count' not in filtered_data:
            filtered_data['comments_count'] = 0
        
        return cls(**filtered_data)
