"""
Task Repository

Provides CRUD operations for tasks in PostgreSQL database.
"""

from datetime import datetime
from typing import Optional, List, Dict, Any

from .connection import DatabaseConnection, get_db_connection
from utils.logger import get_logger

logger = get_logger("db.task_repository")


class TaskRepository:
    """
    Repository for task database operations.
    
    Provides methods for:
    - Creating tasks
    - Reading tasks with filtering
    - Updating task fields
    - Deleting tasks
    """
    
    def __init__(self, db: Optional[DatabaseConnection] = None):
        """
        Initialize task repository.
        
        Args:
            db: Optional database connection. If None, uses global connection.
        """
        self.db = db or get_db_connection()
        logger.debug("TaskRepository initialized")
    
    def create(self, task_data: Dict[str, Any]) -> Optional[str]:
        """
        Create a new task in the database.
        
        Args:
            task_data: Dictionary containing task fields
            
        Returns:
            Task ID if created successfully, None otherwise
        """
        try:
            # Parse timestamps
            created_at = self._parse_timestamp(task_data.get("created_at")) or datetime.utcnow()
            updated_at = self._parse_timestamp(task_data.get("updated_at")) or datetime.utcnow()
            
            query = """
                INSERT INTO tasks (
                    task_id, title, description, priority, status, progress,
                    assignee_id, assignee_name, signal_id, project_name,
                    attachments_count, comments_count, created_at, updated_at
                ) VALUES (
                    %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s
                )
                ON CONFLICT (task_id) DO UPDATE SET
                    title = EXCLUDED.title,
                    description = EXCLUDED.description,
                    priority = EXCLUDED.priority,
                    status = EXCLUDED.status,
                    progress = EXCLUDED.progress,
                    assignee_id = EXCLUDED.assignee_id,
                    assignee_name = EXCLUDED.assignee_name,
                    signal_id = EXCLUDED.signal_id,
                    project_name = EXCLUDED.project_name,
                    attachments_count = EXCLUDED.attachments_count,
                    comments_count = EXCLUDED.comments_count,
                    updated_at = NOW()
                RETURNING task_id
            """
            
            # Handle empty signal_id
            signal_id = task_data.get("signal_id")
            if signal_id == "":
                signal_id = None
            
            params = (
                task_data.get("task_id"),
                task_data.get("title"),
                task_data.get("description"),
                task_data.get("priority", "medium"),
                task_data.get("status", "backlog"),
                task_data.get("progress", 0),
                task_data.get("assignee_id"),
                task_data.get("assignee_name"),
                signal_id,
                task_data.get("project_name"),
                task_data.get("attachments_count", 0),
                task_data.get("comments_count", 0),
                created_at,
                updated_at,
            )
            
            result = self.db.execute(query, params)
            
            if result and result[0]:
                task_id = result[0].get("task_id")
                logger.info(f"✅ Created/updated task in database: {task_id}")
                return task_id
            
            return None
            
        except Exception as e:
            logger.error(f"❌ Failed to create task: {e}", exc_info=True)
            return None
    
    def get_by_id(self, task_id: str) -> Optional[Dict[str, Any]]:
        """
        Get a task by ID.
        
        Args:
            task_id: Task ID to retrieve
            
        Returns:
            Task data dictionary or None if not found
        """
        try:
            query = "SELECT * FROM tasks WHERE task_id = %s"
            result = self.db.execute(query, (task_id,))
            
            if result and result[0]:
                return self._row_to_dict(result[0])
            
            return None
            
        except Exception as e:
            logger.error(f"❌ Failed to get task {task_id}: {e}", exc_info=True)
            return None
    
    def get_all(
        self,
        limit: Optional[int] = None,
        offset: int = 0,
        signal_id: Optional[str] = None,
        priority: Optional[str] = None,
        status: Optional[str] = None,
        project_name: Optional[str] = None,
        assignee_id: Optional[str] = None,
        channel_name: Optional[str] = None,
        order_by: str = "created_at",
        order_desc: bool = True,
    ) -> List[Dict[str, Any]]:
        """
        Get tasks with optional filtering.
        
        Args:
            limit: Maximum number of tasks to return
            offset: Number of tasks to skip
            signal_id: Filter by linked signal ID
            priority: Filter by priority level
            status: Filter by status (backlog, in_progress, done)
            project_name: Filter by project name
            assignee_id: Filter by assignee ID
            channel_name: Filter by channel name (joins with signals table)
            order_by: Field to order by
            order_desc: Whether to order descending
            
        Returns:
            List of task dictionaries
        """
        try:
            # Build query with filters
            conditions = []
            params = []
            
            # Determine if we need to join with signals table
            needs_join = channel_name is not None
            
            if signal_id:
                conditions.append("t.signal_id = %s" if needs_join else "signal_id = %s")
                params.append(signal_id)
            
            if priority:
                conditions.append("t.priority = %s" if needs_join else "priority = %s")
                params.append(priority)
            
            if status:
                conditions.append("t.status = %s" if needs_join else "status = %s")
                params.append(status)
            
            if project_name:
                conditions.append("t.project_name = %s" if needs_join else "project_name = %s")
                params.append(project_name)
            
            if assignee_id:
                conditions.append("t.assignee_id = %s" if needs_join else "assignee_id = %s")
                params.append(assignee_id)
            
            if channel_name:
                conditions.append("s.channel_name = %s")
                params.append(channel_name)
            
            # Build WHERE clause
            where_clause = ""
            if conditions:
                where_clause = "WHERE " + " AND ".join(conditions)
            
            # Validate order_by to prevent SQL injection
            valid_order_fields = ["created_at", "updated_at", "priority", "title", "status", "progress"]
            if order_by not in valid_order_fields:
                order_by = "created_at"
            
            order_direction = "DESC" if order_desc else "ASC"
            
            # Build full query
            if needs_join:
                query = f"""
                    SELECT t.* FROM tasks t
                    LEFT JOIN signals s ON t.signal_id = s.signal_id
                    {where_clause}
                    ORDER BY t.{order_by} {order_direction}
                """
            else:
                query = f"""
                    SELECT * FROM tasks
                    {where_clause}
                    ORDER BY {order_by} {order_direction}
                """
            
            if limit:
                query += f" LIMIT {int(limit)}"
            
            if offset:
                query += f" OFFSET {int(offset)}"
            
            result = self.db.execute(query, tuple(params) if params else None)
            
            if result:
                return [self._row_to_dict(row) for row in result]
            
            return []
            
        except Exception as e:
            logger.error(f"❌ Failed to get tasks: {e}", exc_info=True)
            return []
    
    def get_by_signal_id(self, signal_id: str) -> List[Dict[str, Any]]:
        """
        Get all tasks linked to a specific signal.
        
        Args:
            signal_id: Signal ID to look up
            
        Returns:
            List of task dictionaries
        """
        return self.get_all(signal_id=signal_id)
    
    def update(self, task_id: str, updates: Dict[str, Any]) -> bool:
        """
        Update a task's fields.
        
        Args:
            task_id: Task ID to update
            updates: Dictionary of fields to update
            
        Returns:
            True if updated successfully, False otherwise
        """
        try:
            if not updates:
                return True
            
            # Build SET clause
            set_parts = []
            params = []
            
            # Handle each updatable field
            updatable_fields = [
                "title", "description", "priority", "status", "progress",
                "assignee_id", "assignee_name", "signal_id", "project_name",
                "attachments_count", "comments_count"
            ]
            
            for field in updatable_fields:
                if field in updates:
                    set_parts.append(f"{field} = %s")
                    value = updates[field]
                    # Handle empty signal_id
                    if field == "signal_id" and value == "":
                        value = None
                    params.append(value)
            
            if not set_parts:
                return True
            
            # Always update updated_at
            set_parts.append("updated_at = NOW()")
            
            # Add task_id to params
            params.append(task_id)
            
            query = f"""
                UPDATE tasks
                SET {", ".join(set_parts)}
                WHERE task_id = %s
            """
            
            self.db.execute(query, tuple(params))
            logger.info(f"✅ Updated task {task_id}")
            return True
            
        except Exception as e:
            logger.error(f"❌ Failed to update task {task_id}: {e}", exc_info=True)
            return False
    
    def delete(self, task_id: str) -> bool:
        """
        Delete a task.
        
        Args:
            task_id: Task ID to delete
            
        Returns:
            True if deleted successfully, False otherwise
        """
        try:
            query = "DELETE FROM tasks WHERE task_id = %s"
            self.db.execute(query, (task_id,))
            logger.info(f"✅ Deleted task {task_id}")
            return True
        except Exception as e:
            logger.error(f"❌ Failed to delete task {task_id}: {e}", exc_info=True)
            return False
    
    def exists(self, task_id: str) -> bool:
        """
        Check if a task exists.
        
        Args:
            task_id: Task ID to check
            
        Returns:
            True if exists, False otherwise
        """
        try:
            result = self.db.execute(
                "SELECT 1 FROM tasks WHERE task_id = %s",
                (task_id,)
            )
            return bool(result)
        except Exception as e:
            logger.error(f"❌ Failed to check task existence: {e}", exc_info=True)
            return False
    
    def get_stats(self) -> Dict[str, Any]:
        """
        Get statistics about tasks.
        
        Returns:
            Dictionary with task statistics
        """
        try:
            stats = {
                "total_tasks": 0,
                "priority_breakdown": {},
                "tasks_with_signals": 0,
                "tasks_without_signals": 0,
            }
            
            # Total count
            result = self.db.execute("SELECT COUNT(*) as total FROM tasks")
            if result and result[0]:
                stats["total_tasks"] = result[0].get("total", 0)
            
            # Priority breakdown
            result = self.db.execute("""
                SELECT priority, COUNT(*) as count
                FROM tasks
                GROUP BY priority
            """)
            if result:
                stats["priority_breakdown"] = {
                    row.get("priority", "unknown"): row.get("count", 0)
                    for row in result
                }
            
            # Tasks with/without signals
            result = self.db.execute("""
                SELECT 
                    COUNT(*) FILTER (WHERE signal_id IS NOT NULL) as with_signals,
                    COUNT(*) FILTER (WHERE signal_id IS NULL) as without_signals
                FROM tasks
            """)
            if result and result[0]:
                stats["tasks_with_signals"] = result[0].get("with_signals", 0)
                stats["tasks_without_signals"] = result[0].get("without_signals", 0)
            
            return stats
            
        except Exception as e:
            logger.error(f"❌ Failed to get task stats: {e}", exc_info=True)
            return {}
    
    def _row_to_dict(self, row: Dict[str, Any]) -> Dict[str, Any]:
        """
        Convert database row to task dictionary.
        
        Handles timestamp formatting.
        
        Args:
            row: Database row dictionary
            
        Returns:
            Formatted task dictionary
        """
        result = dict(row)
        
        # Convert datetime objects to ISO strings
        for field in ["created_at", "updated_at"]:
            if field in result and result[field]:
                if hasattr(result[field], "isoformat"):
                    result[field] = result[field].isoformat()
        
        # Convert None signal_id to empty string for consistency
        if result.get("signal_id") is None:
            result["signal_id"] = ""
        
        # Set defaults for new fields if missing
        if "status" not in result or result["status"] is None:
            result["status"] = "backlog"
        if "progress" not in result or result["progress"] is None:
            result["progress"] = 0
        if "attachments_count" not in result or result["attachments_count"] is None:
            result["attachments_count"] = 0
        if "comments_count" not in result or result["comments_count"] is None:
            result["comments_count"] = 0
        
        return result
    
    def _parse_timestamp(self, value: Any) -> Optional[datetime]:
        """
        Parse timestamp from various formats.
        
        Args:
            value: Timestamp value (string, datetime, or None)
            
        Returns:
            datetime object or None
        """
        if value is None:
            return None
        
        if isinstance(value, datetime):
            return value
        
        if isinstance(value, str):
            try:
                return datetime.fromisoformat(value.replace("Z", "+00:00"))
            except ValueError:
                pass
        
        return None
