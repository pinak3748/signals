"""
Email Message Factory

Concrete implementation of BaseMessageFactory for Gmail messages.
Handles email aggregation with debouncing and produces standardized
ProcessedMessage objects.
"""

import asyncio
import os
import threading
from typing import Dict, Any, Callable, Optional
from datetime import datetime
import uuid

from .base_factory import BaseMessageFactory, ProcessedMessage
from .message_buffer import MessageBufferManager, MessageBuffer
from utils.logger import get_logger

logger = get_logger("factory.email")


class EmailMessageFactory(BaseMessageFactory):
    """
    Email-specific implementation of the message factory.
    
    Features:
    - Debounced message aggregation (groups sequential emails in same thread)
    - Identifies internal vs external senders
    - Handles email threads separately
    - Provides stats and monitoring
    """
    
    # Emails to ignore (conversational noise)
    IGNORE_PATTERNS = [
        "ok", "okay", "thanks", "thank you", "noted", "got it",
        "re:", "fwd:", "fwd",  # Common email prefixes (but keep if there's actual content)
    ]
    
    def __init__(
        self,
        callback: Callable[[ProcessedMessage], None],
        debounce_seconds: Optional[int] = None,
        max_buffer_size: Optional[int] = None,
        external_domains: Optional[list] = None,
        monitored_addresses: Optional[list] = None,
    ):
        """
        Initialize the Email factory.
        
        Args:
            callback: Function to invoke with ProcessedMessage
            debounce_seconds: Wait time after last email (default: 60)
            max_buffer_size: Max emails per buffer (default: 50)
            external_domains: List of email domains considered external/clients
            monitored_addresses: List of email addresses to monitor
        """
        super().__init__(callback)
        
        # Configuration
        self.debounce_seconds = debounce_seconds or int(os.getenv("DEBOUNCE_SECONDS", "60"))
        self.max_buffer_size = max_buffer_size or int(os.getenv("MAX_BUFFER_SIZE", "50"))
        
        # External sender identification
        self.external_domains = set(external_domains or [])
        self.monitored_addresses = set(monitored_addresses or [])
        
        # Buffer manager
        self.buffer_manager = MessageBufferManager(
            debounce_seconds=self.debounce_seconds,
            max_buffer_size=self.max_buffer_size,
            flush_callback=self._on_buffer_flush,
        )
        
        # Event loop for async operations
        self._loop: Optional[asyncio.AbstractEventLoop] = None
        self._loop_thread: Optional[threading.Thread] = None
        
        # Statistics
        self.stats = {
            "emails_received": 0,
            "emails_filtered": 0,
            "emails_processed": 0,
            "errors": 0,
        }
    
    def ingest_message(self, raw_email: Dict[str, Any]) -> None:
        """
        Receive a raw email and add it to the appropriate buffer.
        
        Args:
            raw_email: Parsed email data from GmailClient
        """
        self.stats["emails_received"] += 1
        logger.debug(f"Received email (total: {self.stats['emails_received']})")
        
        # Filter out emails we don't want to process
        if self._should_ignore_email(raw_email):
            self.stats["emails_filtered"] += 1
            logger.debug(f"Email filtered (total filtered: {self.stats['emails_filtered']})")
            return
        
        # Extract relevant data
        try:
            # Use email address as channel_id/channel_name
            sender_email = raw_email.get("sender_email", "")
            channel_id = sender_email  # Email address as channel
            channel_name = sender_email  # Same for display
            
            sender_id = sender_email
            sender_name = raw_email.get("sender_name", sender_email)
            
            # Determine if sender is external (client) or internal (team)
            sender_type = self._determine_sender_type(sender_email)
            
            thread_id = raw_email.get("thread_id")
            
            # Combine subject and body for message text
            subject = raw_email.get("subject", "")
            body = raw_email.get("body", "")
            
            # Format: "Subject: ...\n\nBody..."
            message_text = f"Subject: {subject}\n\n{body}" if subject else body
            
            message_data = {
                "text": message_text,
                "timestamp": raw_email.get("date") or raw_email.get("internal_date"),
                "subject": subject,
                "body": body,
                "raw": raw_email,  # Keep original for reference
            }
            
            # Add to buffer (async operation)
            if self._loop and self._loop.is_running():
                logger.debug(f"Adding email to buffer: sender={sender_name}, type={sender_type}, thread={thread_id}")
                asyncio.run_coroutine_threadsafe(
                    self.buffer_manager.add_message(
                        channel_id=channel_id,
                        channel_name=channel_name,
                        sender_id=sender_id,
                        sender_name=sender_name,
                        sender_type=sender_type,
                        message_data=message_data,
                        thread_id=thread_id,
                    ),
                    self._loop
                )
                self.stats["emails_processed"] += 1
            else:
                logger.warning("Event loop not running, email not processed")
        
        except Exception as e:
            self.stats["errors"] += 1
            logger.error(f"Error ingesting email: {e}", exc_info=True)
    
    def _should_ignore_email(self, raw_email: Dict[str, Any]) -> bool:
        """
        Determine if an email should be ignored.
        
        Filters out:
        - Empty emails
        - Auto-replies
        - Out-of-office messages
        - Conversational acknowledgments
        """
        subject = raw_email.get("subject", "").strip().lower()
        body = raw_email.get("body", "").strip().lower()
        
        # Check if email is empty
        if not subject and not body:
            return True
        
        # Check for auto-reply patterns
        auto_reply_patterns = [
            "out of office",
            "automatic reply",
            "auto-reply",
            "vacation",
            "away from",
        ]
        if any(pattern in subject or pattern in body for pattern in auto_reply_patterns):
            return True
        
        # Check if it's just a simple acknowledgment
        # Only ignore if body is very short and matches patterns
        if len(body) < 50:  # Short emails
            if body in self.IGNORE_PATTERNS:
                return True
            # Check if it's just "re: " or "fwd: " with nothing else
            if subject.startswith("re:") and len(body) < 20:
                return True
        
        return False
    
    def _determine_sender_type(self, email: str) -> str:
        """
        Determine if sender is external (client) or internal (team).
        
        Returns:
            "external" or "internal"
        """
        if not email:
            return "internal"
        
        # Extract domain
        if "@" in email:
            domain = email.split("@")[-1].lower()
            if domain in self.external_domains:
                return "external"
            
            # Also check if email address itself is in monitored list
            if email.lower() in [addr.lower() for addr in self.monitored_addresses]:
                return "external"
        
        # Default to internal
        return "internal"
    
    def _on_buffer_flush(self, buffer: MessageBuffer) -> None:
        """
        Called when a buffer is flushed (debounce timer expired).
        
        Converts MessageBuffer to ProcessedMessage and invokes callback.
        """
        try:
            # Get primary sender (for emails, typically all messages are from same sender)
            primary_sender = buffer.get_primary_sender()
            
            # Get message IDs from raw messages for linking
            raw_messages_list = []
            message_ids = []
            for msg in buffer.messages:
                raw = msg.get("raw", {})
                if raw:
                    raw_messages_list.append(raw)
                    if raw.get("message_id"):
                        message_ids.append(raw["message_id"])
            
            # Use first message_id as primary, or generate UUID
            primary_message_id = message_ids[0] if message_ids else str(uuid.uuid4())
            
            # Create ProcessedMessage
            processed_message = ProcessedMessage(
                message_id=primary_message_id,
                source_type="email",
                aggregated_text=buffer.get_combined_text(),  # Already includes sender names if multiple
                message_count=buffer.get_message_count(),
                channel_id=buffer.channel_id,
                channel_name=buffer.channel_name,
                sender_id=primary_sender["sender_id"],
                sender_name=primary_sender["sender_name"],
                sender_type=primary_sender["sender_type"],
                first_message_timestamp=buffer.first_message_ts or "",
                last_message_timestamp=buffer.last_message_ts or "",
                processed_at=datetime.utcnow().isoformat(),
                thread_id=buffer.thread_id,
                raw_messages=raw_messages_list,
                extra_metadata={
                    "buffer_id": buffer.buffer_id,
                    "debounce_seconds": self.debounce_seconds,
                    "message_ids": message_ids,  # Store all message IDs for linking
                    "sender_count": len(buffer.senders),
                },
            )
            
            self.stats["emails_processed"] += 1
            
            # Invoke callback
            self._invoke_callback(processed_message)
        
        except Exception as e:
            self.stats["errors"] += 1
            logger.error(f"Error processing buffer flush: {e}", exc_info=True)
    
    def start(self) -> None:
        """Start the factory and event loop for async operations."""
        if self.is_running:
            logger.warning("Factory already running")
            return
        
        self.is_running = True
        
        # Create event loop in a background thread
        loop_ready = threading.Event()
        
        def run_event_loop():
            """Run the event loop in this thread."""
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            self._loop = loop
            loop_ready.set()
            loop.run_forever()
        
        self._loop_thread = threading.Thread(target=run_event_loop, daemon=True)
        self._loop_thread.start()
        
        # Wait for the loop to be ready
        loop_ready.wait(timeout=2)
        
        if not self._loop:
            logger.error("Failed to start event loop")
            raise RuntimeError("Failed to start event loop")
        
        logger.info(f"EmailMessageFactory started (debounce: {self.debounce_seconds}s)")
    
    def stop(self) -> None:
        """Stop the factory and flush all pending buffers."""
        if not self.is_running:
            logger.debug("Factory not running, nothing to stop")
            return
        
        logger.info("Stopping EmailMessageFactory...")
        
        # Flush all pending buffers
        if self._loop and self._loop.is_running():
            try:
                logger.info("Flushing all pending buffers...")
                asyncio.run_coroutine_threadsafe(
                    self.buffer_manager.flush_all(),
                    self._loop
                ).result(timeout=10)
                logger.info("All buffers flushed successfully")
            except Exception as e:
                logger.error(f"Error flushing buffers: {e}", exc_info=True)
        
        # Stop the event loop
        if self._loop and self._loop.is_running():
            logger.debug("Stopping event loop...")
            self._loop.call_soon_threadsafe(self._loop.stop)
        
        # Wait for thread to finish
        if self._loop_thread and self._loop_thread.is_alive():
            self._loop_thread.join(timeout=2)
        
        self.is_running = False
        logger.info("EmailMessageFactory stopped")
    
    def get_stats(self) -> Dict[str, Any]:
        """Get comprehensive statistics about factory operation."""
        return {
            "factory": "EmailMessageFactory",
            "is_running": self.is_running,
            "config": {
                "debounce_seconds": self.debounce_seconds,
                "max_buffer_size": self.max_buffer_size,
                "external_domain_count": len(self.external_domains),
                "monitored_address_count": len(self.monitored_addresses),
            },
            "stats": self.stats,
            "buffer_stats": self.buffer_manager.get_stats(),
            "active_buffers": self.buffer_manager.get_active_buffer_info(),
        }
