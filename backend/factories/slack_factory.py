"""
Slack Message Factory

Concrete implementation of BaseMessageFactory for Slack messages.
Handles message aggregation with debouncing and produces standardized
ProcessedMessage objects.

This factory is responsible for:
1. Receiving raw Slack messages
2. Filtering out noise (bot messages, acknowledgments, etc.)
3. Aggregating sequential messages from the same sender
4. Applying debounce logic (60-second default)
5. Producing ProcessedMessage objects for downstream processing
"""

import asyncio
import os
import threading
from typing import Dict, Any, Callable, Optional
from datetime import datetime
import uuid

from .base_factory import BaseMessageFactory, ProcessedMessage
from .message_buffer import MessageBufferManager, MessageBuffer
from services.user_mention_resolver import UserMentionResolver
from utils.logger import get_logger

logger = get_logger("factory.slack")


class SlackMessageFactory(BaseMessageFactory):
    """
    Slack-specific implementation of the message factory.
    
    Features:
    - Debounced message aggregation (groups sequential messages)
    - Filters out bot messages and noise
    - Identifies internal vs external senders
    - Handles threaded messages separately
    - Provides stats and monitoring
    """
    
    # Messages to ignore (conversational noise)
    IGNORE_PATTERNS = [
        "ok", "okay", "thanks", "thank you", "noted", "got it",
        "👍", "✅", "👌", ":thumbsup:", ":white_check_mark:",
    ]
    
    def __init__(
        self,
        callback: Callable[[ProcessedMessage], None],
        debounce_seconds: Optional[int] = None,
        max_buffer_size: Optional[int] = None,
        external_user_ids: Optional[list] = None,
        external_domains: Optional[list] = None,
        web_client: Optional[Any] = None,
    ):
        """
        Initialize the Slack factory.
        
        Args:
            callback: Function to invoke with ProcessedMessage
            debounce_seconds: Wait time after last message (default: 60)
            max_buffer_size: Max messages per buffer (default: 50)
            external_user_ids: List of Slack user IDs considered external/clients
            external_domains: List of email domains considered external (e.g., "@client.com")
            web_client: Slack WebClient instance for user mention resolution
        """
        super().__init__(callback)
        
        # Configuration
        self.debounce_seconds = debounce_seconds or int(os.getenv("DEBOUNCE_SECONDS", "60"))
        self.max_buffer_size = max_buffer_size or int(os.getenv("MAX_BUFFER_SIZE", "50"))
        
        # External sender identification
        self.external_user_ids = set(external_user_ids or [])
        self.external_domains = set(external_domains or [])
        
        # User mention resolver
        self.mention_resolver = UserMentionResolver(web_client=web_client) if web_client else None
        
        # Buffer manager
        self.buffer_manager = MessageBufferManager(
            debounce_seconds=self.debounce_seconds,
            max_buffer_size=self.max_buffer_size,
            flush_callback=self._on_buffer_flush,
        )
        
        # Event loop for async operations
        self._loop: Optional[asyncio.AbstractEventLoop] = None
        self._background_task: Optional[asyncio.Task] = None
        self._loop_thread: Optional[threading.Thread] = None
        self._loop_thread: Optional[threading.Thread] = None
        
        # Statistics
        self.stats = {
            "messages_received": 0,
            "messages_filtered": 0,
            "messages_processed": 0,
            "errors": 0,
        }
    
    def ingest_message(self, raw_message: Dict[str, Any]) -> None:
        """
        Receive a raw Slack message and add it to the appropriate buffer.
        
        Args:
            raw_message: Raw message data from SlackRealtimeListener
        """
        self.stats["messages_received"] += 1
        logger.debug(f"Received message (total: {self.stats['messages_received']})")
        
        # Filter out messages we don't want to process
        if self._should_ignore_message(raw_message):
            self.stats["messages_filtered"] += 1
            logger.debug(f"Message filtered (total filtered: {self.stats['messages_filtered']})")
            return
        
        # Extract relevant data
        try:
            channel_id = raw_message.get("channel", {}).get("id", "")
            channel_name = raw_message.get("channel", {}).get("name", "unknown")
            
            user_info = raw_message.get("user", {})
            sender_id = user_info.get("id", "")
            sender_name = user_info.get("name") or user_info.get("real_name") or "unknown"
            sender_email = user_info.get("email", "")
            
            # Determine if sender is external (client) or internal (team)
            sender_type = self._determine_sender_type(sender_id, sender_email)
            
            thread_id = raw_message.get("thread_ts")
            
            # Get message text and replace user mentions
            message_text = raw_message.get("text", "")
            if self.mention_resolver and message_text:
                message_text = self.mention_resolver.replace_mentions(message_text)
            
            message_data = {
                "text": message_text,
                "timestamp": raw_message.get("slack_timestamp") or raw_message.get("timestamp"),
                "raw": raw_message,  # Keep original for reference
            }
            
            # Add to buffer (async operation)
            if self._loop and self._loop.is_running():
                logger.debug(f"Adding message to buffer: channel={channel_name}, sender={sender_name}, type={sender_type}")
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
                self.stats["messages_processed"] += 1
            else:
                logger.warning("Event loop not running, message not processed")
        
        except Exception as e:
            self.stats["errors"] += 1
            logger.error(f"Error ingesting message: {e}", exc_info=True)
    
    def _should_ignore_message(self, raw_message: Dict[str, Any]) -> bool:
        """
        Determine if a message should be ignored.
        
        Filters out:
        - Bot messages
        - System messages
        - Empty messages
        - Conversational acknowledgments
        """
        # Check if it's a bot message
        user_info = raw_message.get("user", {})
        if user_info.get("is_bot", False):
            return True
        
        # Check subtype
        subtype = raw_message.get("subtype")
        if subtype in ["bot_message", "channel_join", "channel_leave", "channel_topic", "channel_purpose"]:
            return True
        
        # Check if message is empty
        text = raw_message.get("text", "").strip().lower()
        if not text:
            return True
        
        # Check if it's just a simple acknowledgment
        if text in self.IGNORE_PATTERNS:
            return True
        
        # Check if it's only emojis
        if all(char in "👍✅👌🎉" or char == " " for char in text):
            return True
        
        return False
    
    def _determine_sender_type(self, user_id: str, email: str) -> str:
        """
        Determine if sender is external (client) or internal (team).
        
        Returns:
            "external" or "internal"
        """
        # Check if user ID is in external list
        if user_id in self.external_user_ids:
            return "external"
        
        # Check if email domain is external
        if email:
            domain = email.split("@")[-1] if "@" in email else ""
            if domain in self.external_domains:
                return "external"
        
        # Default to internal
        return "internal"
    
    def _on_buffer_flush(self, buffer: MessageBuffer) -> None:
        """
        Called when a buffer is flushed (debounce timer expired).
        
        Converts MessageBuffer to ProcessedMessage and invokes callback.
        All messages from the channel conversation are processed together.
        """
        try:
            # Get primary sender (prefers external/client senders)
            primary_sender = buffer.get_primary_sender()
            
            # Extract raw messages (remove sender info we added)
            raw_messages = []
            for msg in buffer.messages:
                raw = msg.get("raw")
                if raw:
                    raw_messages.append(raw)
                else:
                    # Fallback: create raw message from stored data
                    raw_msg = {k: v for k, v in msg.items() if k not in ["sender_id", "sender_name", "sender_type"]}
                    raw_messages.append(raw_msg)
            
            # Create ProcessedMessage
            processed_message = ProcessedMessage(
                message_id=str(uuid.uuid4()),
                source_type="slack",
                aggregated_text=buffer.get_combined_text(),  # Already includes sender names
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
                raw_messages=raw_messages,
                extra_metadata={
                    "buffer_id": buffer.buffer_id,
                    "debounce_seconds": self.debounce_seconds,
                    "sender_count": len(buffer.senders),
                    "all_senders": [
                        {"id": sid, "name": info["name"], "type": info["type"]}
                        for sid, info in buffer.senders.items()
                    ],
                },
            )
            
            self.stats["messages_processed"] += 1
            
            # Invoke callback
            self._invoke_callback(processed_message)
        
        except Exception as e:
            self.stats["errors"] += 1
            logger.error(f"Error processing buffer flush: {e}", exc_info=True)
    
    def start(self) -> None:
        """
        Start the factory and event loop for async operations.
        """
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
            self._loop = loop  # Store reference for use from other threads
            loop_ready.set()  # Signal that loop is ready
            loop.run_forever()
        
        self._loop_thread = threading.Thread(target=run_event_loop, daemon=True)
        self._loop_thread.start()
        
        # Wait for the loop to be ready
        loop_ready.wait(timeout=2)
        
        if not self._loop:
            logger.error("Failed to start event loop")
            raise RuntimeError("Failed to start event loop")
        
        logger.info(f"SlackMessageFactory started (debounce: {self.debounce_seconds}s)")
    
    def stop(self) -> None:
        """
        Stop the factory and flush all pending buffers.
        """
        if not self.is_running:
            logger.debug("Factory not running, nothing to stop")
            return
        
        logger.info("Stopping SlackMessageFactory...")
        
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
        logger.info("SlackMessageFactory stopped")
    
    def get_stats(self) -> Dict[str, Any]:
        """
        Get comprehensive statistics about factory operation.
        """
        return {
            "factory": "SlackMessageFactory",
            "is_running": self.is_running,
            "config": {
                "debounce_seconds": self.debounce_seconds,
                "max_buffer_size": self.max_buffer_size,
                "external_user_count": len(self.external_user_ids),
                "external_domain_count": len(self.external_domains),
            },
            "stats": self.stats,
            "buffer_stats": self.buffer_manager.get_stats(),
            "active_buffers": self.buffer_manager.get_active_buffer_info(),
        }
    
    # Additional helper methods
    
    def add_external_user(self, user_id: str) -> None:
        """Add a user ID to the external (client) list."""
        self.external_user_ids.add(user_id)
    
    def add_external_domain(self, domain: str) -> None:
        """Add an email domain to the external (client) list."""
        self.external_domains.add(domain)
    
    def remove_external_user(self, user_id: str) -> None:
        """Remove a user ID from the external list."""
        self.external_user_ids.discard(user_id)
    
    def remove_external_domain(self, domain: str) -> None:
        """Remove an email domain from the external list."""
        self.external_domains.discard(domain)
