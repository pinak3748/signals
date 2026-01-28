"""
Signal Repository

Provides CRUD operations for signals in PostgreSQL database.
"""

import json
from datetime import datetime
from typing import Optional, List, Dict, Any

from .connection import DatabaseConnection, get_db_connection
from utils.logger import get_logger

logger = get_logger("db.signal_repository")


class SignalRepository:
    """
    Repository for signal database operations.
    
    Provides methods for:
    - Creating signals
    - Reading signals with filtering
    - Updating signal fields
    - Deleting signals
    - Bulk operations
    """
    
    def __init__(self, db: Optional[DatabaseConnection] = None):
        """
        Initialize signal repository.
        
        Args:
            db: Optional database connection. If None, uses global connection.
        """
        self.db = db or get_db_connection()
        logger.debug("SignalRepository initialized")
    
    def create(self, signal_data: Dict[str, Any]) -> Optional[str]:
        """
        Create a new signal in the database.
        
        Args:
            signal_data: Dictionary containing signal fields
            
        Returns:
            Signal ID if created successfully, None otherwise
        """
        try:
            # Prepare JSONB fields
            extracted_tasks = signal_data.get("extracted_tasks")
            tags = signal_data.get("tags")
            extra_metadata = signal_data.get("extra_metadata")
            links = signal_data.get("links")
            
            # Convert to JSON strings for JSONB columns
            extracted_tasks_json = json.dumps(extracted_tasks) if extracted_tasks else None
            tags_json = json.dumps(tags) if tags else None
            extra_metadata_json = json.dumps(extra_metadata) if extra_metadata else None
            links_json = json.dumps(links) if links else None
            
            # Parse timestamps
            first_ts = self._parse_timestamp(signal_data.get("first_message_timestamp"))
            last_ts = self._parse_timestamp(signal_data.get("last_message_timestamp"))
            created_at = self._parse_timestamp(signal_data.get("created_at")) or datetime.utcnow()
            
            query = """
                INSERT INTO signals (
                    signal_id, source_type, aggregated_text, message_count,
                    channel_id, channel_name, sender_id, sender_name, sender_type,
                    first_message_timestamp, last_message_timestamp, created_at,
                    priority, needs_reply, message_type, actionability, sentiment,
                    extracted_tasks, thread_id, project_name, tags,
                    extra_metadata, slack_message_link, email_message_link,
                    links, is_file, status, draft_reply
                ) VALUES (
                    %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s,
                    %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s
                )
                ON CONFLICT (signal_id) DO UPDATE SET
                    source_type = EXCLUDED.source_type,
                    aggregated_text = EXCLUDED.aggregated_text,
                    message_count = EXCLUDED.message_count,
                    channel_id = EXCLUDED.channel_id,
                    channel_name = EXCLUDED.channel_name,
                    sender_id = EXCLUDED.sender_id,
                    sender_name = EXCLUDED.sender_name,
                    sender_type = EXCLUDED.sender_type,
                    first_message_timestamp = EXCLUDED.first_message_timestamp,
                    last_message_timestamp = EXCLUDED.last_message_timestamp,
                    priority = EXCLUDED.priority,
                    needs_reply = EXCLUDED.needs_reply,
                    message_type = EXCLUDED.message_type,
                    actionability = EXCLUDED.actionability,
                    sentiment = EXCLUDED.sentiment,
                    extracted_tasks = EXCLUDED.extracted_tasks,
                    thread_id = EXCLUDED.thread_id,
                    project_name = EXCLUDED.project_name,
                    tags = EXCLUDED.tags,
                    extra_metadata = EXCLUDED.extra_metadata,
                    slack_message_link = EXCLUDED.slack_message_link,
                    email_message_link = EXCLUDED.email_message_link,
                    links = EXCLUDED.links,
                    is_file = EXCLUDED.is_file,
                    draft_reply = EXCLUDED.draft_reply,
                    updated_at = NOW()
                RETURNING signal_id
            """
            
            params = (
                signal_data.get("signal_id"),
                signal_data.get("source_type"),
                signal_data.get("aggregated_text"),
                signal_data.get("message_count", 1),
                signal_data.get("channel_id"),
                signal_data.get("channel_name"),
                signal_data.get("sender_id"),
                signal_data.get("sender_name"),
                signal_data.get("sender_type"),
                first_ts,
                last_ts,
                created_at,
                signal_data.get("priority", "medium"),
                signal_data.get("needs_reply", False),
                signal_data.get("message_type"),
                signal_data.get("actionability"),
                signal_data.get("sentiment"),
                extracted_tasks_json,
                signal_data.get("thread_id"),
                signal_data.get("project_name"),
                tags_json,
                extra_metadata_json,
                signal_data.get("slack_message_link"),
                signal_data.get("email_message_link"),
                links_json,
                signal_data.get("is_file", False),
                signal_data.get("status", "active"),
                signal_data.get("draft_reply"),
            )
            
            result = self.db.execute(query, params)
            
            if result and result[0]:
                signal_id = result[0].get("signal_id")
                logger.info(f"✅ Created/updated signal in database: {signal_id}")
                return signal_id
            
            return None
            
        except Exception as e:
            logger.error(f"❌ Failed to create signal: {e}", exc_info=True)
            return None
    
    def get_by_id(self, signal_id: str) -> Optional[Dict[str, Any]]:
        """
        Get a signal by ID.
        
        Args:
            signal_id: Signal ID to retrieve
            
        Returns:
            Signal data dictionary or None if not found
        """
        try:
            query = "SELECT * FROM signals WHERE signal_id = %s"
            result = self.db.execute(query, (signal_id,))
            
            if result and result[0]:
                return self._row_to_dict(result[0])
            
            return None
            
        except Exception as e:
            logger.error(f"❌ Failed to get signal {signal_id}: {e}", exc_info=True)
            return None
    
    def get_all(
        self,
        limit: Optional[int] = None,
        offset: int = 0,
        sender_type: Optional[str] = None,
        priority: Optional[str] = None,
        needs_reply: Optional[bool] = None,
        project_name: Optional[str] = None,
        tags: Optional[List[str]] = None,
        status: Optional[str] = None,
        source_type: Optional[str] = None,
        order_by: str = "created_at",
        order_desc: bool = True,
    ) -> List[Dict[str, Any]]:
        """
        Get signals with optional filtering.
        
        Args:
            limit: Maximum number of signals to return
            offset: Number of signals to skip
            sender_type: Filter by sender type ("internal" or "external")
            priority: Filter by priority level
            needs_reply: Filter by needs_reply flag
            project_name: Filter by project name
            tags: Filter by tags (signal must have at least one of these tags)
            status: Filter by status ("active", "done", "ignored")
            source_type: Filter by source type ("slack", "email")
            order_by: Field to order by
            order_desc: Whether to order descending
            
        Returns:
            List of signal dictionaries
        """
        try:
            # Build query with filters
            conditions = []
            params = []
            
            if sender_type:
                conditions.append("sender_type = %s")
                params.append(sender_type)
            
            if priority:
                conditions.append("priority = %s")
                params.append(priority)
            
            if needs_reply is not None:
                conditions.append("needs_reply = %s")
                params.append(needs_reply)
            
            if project_name:
                conditions.append("project_name = %s")
                params.append(project_name)
            
            if status:
                conditions.append("status = %s")
                params.append(status)
            else:
                # Default to showing only active signals
                conditions.append("status = %s")
                params.append("active")
            
            if source_type:
                conditions.append("source_type = %s")
                params.append(source_type)
            
            if tags:
                # Check if signal has any of the specified tags
                # Using JSONB containment: tags ?| array['tag1', 'tag2']
                conditions.append("tags ?| %s")
                params.append(tags)
            
            # Build WHERE clause
            where_clause = ""
            if conditions:
                where_clause = "WHERE " + " AND ".join(conditions)
            
            # Validate order_by to prevent SQL injection
            valid_order_fields = [
                "created_at", "updated_at", "priority", "sender_type",
                "project_name", "channel_name", "first_message_timestamp"
            ]
            if order_by not in valid_order_fields:
                order_by = "created_at"
            
            order_direction = "DESC" if order_desc else "ASC"
            
            # Build full query
            query = f"""
                SELECT * FROM signals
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
            logger.error(f"❌ Failed to get signals: {e}", exc_info=True)
            return []
    
    def update(self, signal_id: str, updates: Dict[str, Any]) -> bool:
        """
        Update a signal's fields.
        
        Args:
            signal_id: Signal ID to update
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
                "source_type", "aggregated_text", "message_count",
                "channel_id", "channel_name", "sender_id", "sender_name", "sender_type",
                "priority", "needs_reply", "message_type", "actionability", "sentiment",
                "thread_id", "project_name", "slack_message_link", "email_message_link",
                "is_file", "status", "draft_reply"
            ]
            
            for field in updatable_fields:
                if field in updates:
                    set_parts.append(f"{field} = %s")
                    params.append(updates[field])
            
            # Handle JSONB fields specially
            jsonb_fields = ["extracted_tasks", "tags", "extra_metadata", "links"]
            for field in jsonb_fields:
                if field in updates:
                    set_parts.append(f"{field} = %s")
                    value = updates[field]
                    params.append(json.dumps(value) if value else None)
            
            # Handle timestamp fields
            timestamp_fields = ["first_message_timestamp", "last_message_timestamp"]
            for field in timestamp_fields:
                if field in updates:
                    set_parts.append(f"{field} = %s")
                    params.append(self._parse_timestamp(updates[field]))
            
            if not set_parts:
                return True
            
            # Always update updated_at
            set_parts.append("updated_at = NOW()")
            
            # Add signal_id to params
            params.append(signal_id)
            
            query = f"""
                UPDATE signals
                SET {", ".join(set_parts)}
                WHERE signal_id = %s
            """
            
            self.db.execute(query, tuple(params))
            logger.info(f"✅ Updated signal {signal_id}")
            return True
            
        except Exception as e:
            logger.error(f"❌ Failed to update signal {signal_id}: {e}", exc_info=True)
            return False
    
    def update_status(self, signal_id: str, status: str) -> bool:
        """
        Update a signal's status.
        
        Args:
            signal_id: Signal ID to update
            status: New status ("active", "done", "ignored", "draft")
            
        Returns:
            True if updated successfully, False otherwise
        """
        valid_statuses = ["active", "done", "ignored", "to_do"]
        if status not in valid_statuses:
            logger.warning(f"Invalid status '{status}', must be one of {valid_statuses}")
            return False
        
        return self.update(signal_id, {"status": status})
    
    def delete(self, signal_id: str) -> bool:
        """
        Delete a signal.
        
        Args:
            signal_id: Signal ID to delete
            
        Returns:
            True if deleted successfully, False otherwise
        """
        try:
            query = "DELETE FROM signals WHERE signal_id = %s"
            self.db.execute(query, (signal_id,))
            logger.info(f"✅ Deleted signal {signal_id}")
            return True
        except Exception as e:
            logger.error(f"❌ Failed to delete signal {signal_id}: {e}", exc_info=True)
            return False
    
    def get_stats(self) -> Dict[str, Any]:
        """
        Get statistics about signals.
        
        Returns:
            Dictionary with signal statistics
        """
        try:
            stats = {
                "total_signals": 0,
                "active_signals": 0,
                "done_signals": 0,
                "ignored_signals": 0,
                "external_signals": 0,
                "internal_signals": 0,
                "signals_needing_reply": 0,
                "priority_breakdown": {},
                "source_breakdown": {},
            }
            
            # Total and status counts
            result = self.db.execute("""
                SELECT 
                    COUNT(*) as total,
                    COUNT(*) FILTER (WHERE status = 'active') as active,
                    COUNT(*) FILTER (WHERE status = 'done') as done,
                    COUNT(*) FILTER (WHERE status = 'ignored') as ignored,
                    COUNT(*) FILTER (WHERE sender_type = 'external') as external,
                    COUNT(*) FILTER (WHERE sender_type = 'internal') as internal,
                    COUNT(*) FILTER (WHERE needs_reply = true AND status = 'active') as needs_reply
                FROM signals
            """)
            
            if result and result[0]:
                row = result[0]
                stats["total_signals"] = row.get("total", 0)
                stats["active_signals"] = row.get("active", 0)
                stats["done_signals"] = row.get("done", 0)
                stats["ignored_signals"] = row.get("ignored", 0)
                stats["external_signals"] = row.get("external", 0)
                stats["internal_signals"] = row.get("internal", 0)
                stats["signals_needing_reply"] = row.get("needs_reply", 0)
            
            # Priority breakdown
            result = self.db.execute("""
                SELECT priority, COUNT(*) as count
                FROM signals
                WHERE status = 'active'
                GROUP BY priority
            """)
            
            if result:
                stats["priority_breakdown"] = {
                    row.get("priority", "unknown"): row.get("count", 0)
                    for row in result
                }
            
            # Source breakdown
            result = self.db.execute("""
                SELECT source_type, COUNT(*) as count
                FROM signals
                WHERE status = 'active'
                GROUP BY source_type
            """)
            
            if result:
                stats["source_breakdown"] = {
                    row.get("source_type", "unknown"): row.get("count", 0)
                    for row in result
                }
            
            return stats
            
        except Exception as e:
            logger.error(f"❌ Failed to get signal stats: {e}", exc_info=True)
            return {}
    
    def exists(self, signal_id: str) -> bool:
        """
        Check if a signal exists.
        
        Args:
            signal_id: Signal ID to check
            
        Returns:
            True if exists, False otherwise
        """
        try:
            result = self.db.execute(
                "SELECT 1 FROM signals WHERE signal_id = %s",
                (signal_id,)
            )
            return bool(result)
        except Exception as e:
            logger.error(f"❌ Failed to check signal existence: {e}", exc_info=True)
            return False
    
    def bulk_create(self, signals: List[Dict[str, Any]]) -> int:
        """
        Create multiple signals in a single transaction.
        
        Args:
            signals: List of signal dictionaries
            
        Returns:
            Number of signals created
        """
        created_count = 0
        
        try:
            with self.db.get_connection() as conn:
                for signal_data in signals:
                    try:
                        # Use create method for each signal
                        # In a future optimization, we could use executemany
                        if self.create(signal_data):
                            created_count += 1
                    except Exception as e:
                        logger.warning(f"Failed to create signal in bulk: {e}")
                        continue
            
            logger.info(f"✅ Bulk created {created_count}/{len(signals)} signals")
            return created_count
            
        except Exception as e:
            logger.error(f"❌ Bulk create failed: {e}", exc_info=True)
            return created_count
    
    def _row_to_dict(self, row: Dict[str, Any]) -> Dict[str, Any]:
        """
        Convert database row to signal dictionary.
        
        Handles JSONB fields and timestamp formatting.
        
        Args:
            row: Database row dictionary
            
        Returns:
            Formatted signal dictionary
        """
        result = dict(row)
        
        # Convert datetime objects to ISO strings
        for field in ["created_at", "updated_at", "first_message_timestamp", "last_message_timestamp"]:
            if field in result and result[field]:
                if hasattr(result[field], "isoformat"):
                    result[field] = result[field].isoformat()
        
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
                # Try ISO format
                return datetime.fromisoformat(value.replace("Z", "+00:00"))
            except ValueError:
                pass
            
            try:
                # Try Unix timestamp as string
                ts = float(value)
                return datetime.utcfromtimestamp(ts)
            except (ValueError, TypeError):
                pass
        
        if isinstance(value, (int, float)):
            try:
                return datetime.utcfromtimestamp(value)
            except (ValueError, TypeError):
                pass
        
        logger.warning(f"Could not parse timestamp: {value}")
        return None
