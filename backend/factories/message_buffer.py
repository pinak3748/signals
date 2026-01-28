"""
Message Buffer System for Aggregating Sequential Messages

This module handles the debouncing logic for grouping related messages that
arrive in quick succession. When messages stop arriving for a configured
duration, the buffer is flushed and processed.

Key Concepts:
- Buffer: Holds messages for a specific channel/thread
- Debounce: Wait period after last message before processing
- Timer: Asyncio task that triggers buffer flush
"""

import asyncio
from dataclasses import dataclass, field
from datetime import datetime
from typing import Dict, Any, Optional, List, Callable
from collections import defaultdict
import uuid

from utils.logger import get_logger

logger = get_logger("factory.buffer")


@dataclass
class MessageBuffer:
    """
    Holds aggregated messages for a specific channel/thread.
    
    Each buffer represents a conversation context that will be processed
    together once the debounce period expires. Messages from all senders
    in the same channel/thread are grouped together.
    """
    
    buffer_id: str
    channel_id: str
    channel_name: str
    thread_id: Optional[str] = None
    
    # Messages with sender info: each message dict includes sender_id, sender_name, sender_type
    messages: List[Dict[str, Any]] = field(default_factory=list)
    
    # Track unique senders in this buffer
    senders: Dict[str, Dict[str, Any]] = field(default_factory=dict)  # key: sender_id, value: {name, type}
    
    # Timing
    first_message_ts: Optional[str] = None
    last_message_ts: Optional[str] = None
    created_at: str = field(default_factory=lambda: datetime.utcnow().isoformat())
    
    # Timer management
    timer_task: Optional[asyncio.Task] = None
    
    def add_message(self, message: Dict[str, Any], sender_id: str, sender_name: str, sender_type: str) -> None:
        """Add a message to the buffer with sender information."""
        if not self.first_message_ts:
            self.first_message_ts = message.get("timestamp", datetime.utcnow().isoformat())
        
        self.last_message_ts = message.get("timestamp", datetime.utcnow().isoformat())
        
        # Store sender info with the message
        message_with_sender = {
            **message,
            "sender_id": sender_id,
            "sender_name": sender_name,
            "sender_type": sender_type,
        }
        self.messages.append(message_with_sender)
        
        # Track unique senders
        if sender_id not in self.senders:
            self.senders[sender_id] = {
                "name": sender_name,
                "type": sender_type,
            }
    
    def get_combined_text(self) -> str:
        """Combine all message texts into a single string with sender names."""
        formatted_lines = []
        for msg in self.messages:
            sender_name = msg.get("sender_name", "unknown")
            text = msg.get("text", "").strip()
            if text:
                formatted_lines.append(f"{sender_name}: {text}")
        return "\n".join(formatted_lines)
    
    def get_message_count(self) -> int:
        """Get the number of messages in the buffer."""
        return len(self.messages)
    
    def get_primary_sender(self) -> Dict[str, Any]:
        """
        Get the primary sender info (first sender or most recent external sender).
        Returns sender_id, sender_name, sender_type.
        """
        if not self.messages:
            return {"sender_id": "", "sender_name": "unknown", "sender_type": "internal"}
        
        # Prefer external senders (clients) as primary
        for msg in reversed(self.messages):  # Check from most recent
            if msg.get("sender_type") == "external":
                return {
                    "sender_id": msg.get("sender_id", ""),
                    "sender_name": msg.get("sender_name", "unknown"),
                    "sender_type": msg.get("sender_type", "internal"),
                }
        
        # Fall back to first message sender
        first_msg = self.messages[0]
        return {
            "sender_id": first_msg.get("sender_id", ""),
            "sender_name": first_msg.get("sender_name", "unknown"),
            "sender_type": first_msg.get("sender_type", "internal"),
        }


class MessageBufferManager:
    """
    Manages multiple message buffers with debounce timers.
    
    Responsibilities:
    - Create and manage buffers per channel/thread
    - Handle debounce timers
    - Flush buffers when timers expire
    - Clean up completed buffers
    """
    
    def __init__(
        self,
        debounce_seconds: int = 60,
        max_buffer_size: int = 50,
        flush_callback: Optional[Callable[[MessageBuffer], None]] = None,
    ):
        """
        Initialize the buffer manager.
        
        Args:
            debounce_seconds: Seconds to wait after last message before flushing
            max_buffer_size: Maximum messages per buffer (auto-flush if exceeded)
            flush_callback: Function to call when buffer is flushed
        """
        self.debounce_seconds = debounce_seconds
        self.max_buffer_size = max_buffer_size
        self.flush_callback = flush_callback
        
        # Active buffers: key = (channel_id, thread_id)
        # All messages in the same channel/thread are grouped together
        self.buffers: Dict[tuple, MessageBuffer] = {}
        
        # Statistics
        self.stats = {
            "total_messages_received": 0,
            "total_buffers_flushed": 0,
            "active_buffers": 0,
        }
    
    def _get_buffer_key(
        self,
        channel_id: str,
        thread_id: Optional[str] = None,
    ) -> tuple:
        """
        Generate a unique key for a buffer.
        
        We create separate buffers for:
        - Different channels
        - Different threads within a channel
        
        Note: All senders in the same channel/thread are grouped together
        to batch process the entire conversation after activity stops.
        """
        return (channel_id, thread_id or "main")
    
    async def add_message(
        self,
        channel_id: str,
        channel_name: str,
        sender_id: str,
        sender_name: str,
        sender_type: str,
        message_data: Dict[str, Any],
        thread_id: Optional[str] = None,
    ) -> None:
        """
        Add a message to the appropriate buffer.
        
        All messages in the same channel/thread are grouped together,
        regardless of sender. When activity stops for debounce_seconds,
        all messages are processed together.
        
        If buffer doesn't exist, create it.
        If buffer exists, add message and reset timer.
        If buffer is full, flush immediately.
        """
        buffer_key = self._get_buffer_key(channel_id, thread_id)
        
        # Get or create buffer
        if buffer_key not in self.buffers:
            buffer_id = str(uuid.uuid4())
            self.buffers[buffer_key] = MessageBuffer(
                buffer_id=buffer_id,
                channel_id=channel_id,
                channel_name=channel_name,
                thread_id=thread_id,
            )
            self.stats["active_buffers"] = len(self.buffers)
            logger.debug(f"Created new buffer {buffer_id} for channel={channel_name}")
        
        buffer = self.buffers[buffer_key]
        
        # Add message to buffer with sender info
        buffer.add_message(message_data, sender_id, sender_name, sender_type)
        self.stats["total_messages_received"] += 1
        
        # Cancel existing timer if any (reset debounce on new message)
        if buffer.timer_task and not buffer.timer_task.done():
            buffer.timer_task.cancel()
            logger.debug(f"Reset debounce timer for buffer {buffer.buffer_id} (new message from {sender_name})")
        
        # Check if buffer is full (auto-flush)
        if buffer.get_message_count() >= self.max_buffer_size:
            logger.info(f"Buffer {buffer.buffer_id} reached max size ({self.max_buffer_size}), flushing immediately")
            await self._flush_buffer(buffer_key)
            return
        
        # Start new debounce timer (wait for 1 minute of inactivity)
        buffer.timer_task = asyncio.create_task(
            self._debounce_timer(buffer_key)
        )
    
    async def _debounce_timer(self, buffer_key: tuple) -> None:
        """
        Timer that waits for debounce period then flushes buffer.
        
        Args:
            buffer_key: Key identifying the buffer to flush
        """
        try:
            await asyncio.sleep(self.debounce_seconds)
            await self._flush_buffer(buffer_key)
        except asyncio.CancelledError:
            # Timer was cancelled because new message arrived
            pass
    
    async def _flush_buffer(self, buffer_key: tuple) -> None:
        """
        Flush a buffer and invoke the callback.
        
        Args:
            buffer_key: Key identifying the buffer to flush
        """
        if buffer_key not in self.buffers:
            logger.warning(f"Attempted to flush non-existent buffer: {buffer_key}")
            return
        
        buffer = self.buffers.pop(buffer_key)
        self.stats["active_buffers"] = len(self.buffers)
        self.stats["total_buffers_flushed"] += 1
        
        sender_count = len(buffer.senders)
        sender_names = ", ".join([s["name"] for s in buffer.senders.values()])
        logger.info(f"Flushing buffer {buffer.buffer_id}: {buffer.get_message_count()} messages from {sender_count} sender(s) ({sender_names}) in {buffer.channel_name}")
        
        # Cancel timer if still running
        if buffer.timer_task and not buffer.timer_task.done():
            buffer.timer_task.cancel()
        
        # Invoke callback
        if self.flush_callback:
            try:
                # Run callback in executor to avoid blocking if it's synchronous
                if asyncio.iscoroutinefunction(self.flush_callback):
                    await self.flush_callback(buffer)
                else:
                    loop = asyncio.get_event_loop()
                    await loop.run_in_executor(None, self.flush_callback, buffer)
                logger.debug(f"Buffer {buffer.buffer_id} callback executed successfully")
            except Exception as e:
                logger.error(f"Error in flush callback for buffer {buffer.buffer_id}: {e}", exc_info=True)
    
    async def flush_all(self) -> None:
        """
        Flush all active buffers immediately.
        
        Useful for shutdown or forced processing.
        """
        buffer_count = len(self.buffers)
        logger.info(f"Flushing all {buffer_count} active buffers...")
        buffer_keys = list(self.buffers.keys())
        for buffer_key in buffer_keys:
            await self._flush_buffer(buffer_key)
        logger.info(f"All {buffer_count} buffers flushed")
    
    def get_stats(self) -> Dict[str, Any]:
        """Get current statistics."""
        return {
            **self.stats,
            "debounce_seconds": self.debounce_seconds,
            "max_buffer_size": self.max_buffer_size,
        }
    
    def get_active_buffer_info(self) -> List[Dict[str, Any]]:
        """Get information about all active buffers."""
        result = []
        for buffer in self.buffers.values():
            primary_sender = buffer.get_primary_sender()
            result.append({
                "buffer_id": buffer.buffer_id,
                "channel_id": buffer.channel_id,
                "channel_name": buffer.channel_name,
                "sender_name": primary_sender["sender_name"],
                "sender_type": primary_sender["sender_type"],
                "sender_count": len(buffer.senders),
                "all_senders": list(buffer.senders.values()),
                "message_count": buffer.get_message_count(),
                "first_message_ts": buffer.first_message_ts,
                "last_message_ts": buffer.last_message_ts,
            })
        return result
