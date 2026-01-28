"""
Email Tracking Store

Tracks processed emails to avoid duplicates and enable incremental sync.
"""

import json
from pathlib import Path
from typing import Dict, Any, Optional, Set
from datetime import datetime
from threading import Lock

from utils.logger import get_logger

logger = get_logger("email_tracker")


class EmailTracker:
    """
    Tracks processed emails using message_id and historyId.
    
    Provides:
    - Fast duplicate checking (in-memory set)
    - Persistent storage (JSONL)
    - History ID tracking for incremental sync
    """
    
    def __init__(self, storage_path: Optional[str] = None):
        """
        Initialize email tracker.
        
        Args:
            storage_path: Path to JSONL file for persistence
        """
        self.storage_path = Path(storage_path or "processed_emails.jsonl")
        self._lock = Lock()
        
        # In-memory tracking for fast lookups
        self.processed_message_ids: Set[str] = set()
        self.processed_threads: Dict[str, str] = {}  # thread_id -> latest message_id
        
        # History tracking
        self.latest_history_id: Optional[str] = None
        
        # Load from storage
        self._load_from_storage()
    
    def is_processed(self, message_id: str) -> bool:
        """
        Check if a message has already been processed.
        
        Args:
            message_id: Gmail message ID
            
        Returns:
            True if already processed, False otherwise
        """
        with self._lock:
            return message_id in self.processed_message_ids
    
    def mark_processed(
        self,
        message_id: str,
        thread_id: Optional[str] = None,
        history_id: Optional[str] = None,
        email_address: Optional[str] = None,
    ) -> None:
        """
        Mark an email as processed.
        
        Args:
            message_id: Gmail message ID
            thread_id: Gmail thread ID (optional)
            history_id: Gmail history ID (optional)
            email_address: Email address of sender (optional)
        """
        with self._lock:
            self.processed_message_ids.add(message_id)
            
            if thread_id:
                self.processed_threads[thread_id] = message_id
            
            if history_id:
                self.latest_history_id = history_id
            
            # Persist to storage
            record = {
                "message_id": message_id,
                "thread_id": thread_id,
                "history_id": history_id,
                "email_address": email_address,
                "processed_at": datetime.utcnow().isoformat(),
            }
            self._persist_record(record)
    
    def get_latest_history_id(self) -> Optional[str]:
        """Get the latest history ID."""
        with self._lock:
            return self.latest_history_id
    
    def set_latest_history_id(self, history_id: str) -> None:
        """Set the latest history ID."""
        with self._lock:
            self.latest_history_id = history_id
    
    def get_stats(self) -> Dict[str, Any]:
        """Get tracking statistics."""
        with self._lock:
            return {
                "total_processed": len(self.processed_message_ids),
                "threads_tracked": len(self.processed_threads),
                "latest_history_id": self.latest_history_id,
            }
    
    def _persist_record(self, record: Dict[str, Any]) -> None:
        """Persist a record to JSONL file."""
        try:
            self.storage_path.parent.mkdir(parents=True, exist_ok=True)
            with open(self.storage_path, "a", encoding="utf-8") as f:
                f.write(json.dumps(record) + "\n")
        except Exception as e:
            logger.error(f"Error persisting email record: {e}", exc_info=True)
    
    def _load_from_storage(self) -> None:
        """Load processed emails from storage."""
        if not self.storage_path.exists():
            logger.info("No existing email tracking file found, starting fresh")
            return
        
        try:
            count = 0
            with open(self.storage_path, "r", encoding="utf-8") as f:
                for line in f:
                    if line.strip():
                        try:
                            record = json.loads(line)
                            message_id = record.get("message_id")
                            if message_id:
                                self.processed_message_ids.add(message_id)
                                
                                thread_id = record.get("thread_id")
                                if thread_id:
                                    self.processed_threads[thread_id] = message_id
                                
                                # Track latest history_id
                                history_id = record.get("history_id")
                                if history_id:
                                    if not self.latest_history_id or history_id > self.latest_history_id:
                                        self.latest_history_id = history_id
                                
                                count += 1
                        except json.JSONDecodeError as e:
                            logger.warning(f"Skipping invalid JSON line: {e}")
                            continue
            
            logger.info(f"✅ Loaded {count} processed emails from storage")
            if self.latest_history_id:
                logger.info(f"Latest history ID: {self.latest_history_id}")
        
        except Exception as e:
            logger.error(f"Error loading email tracking: {e}", exc_info=True)
