"""
Base Factory Interface for Communication Channel Message Processing

This module defines the abstract base class that all communication channel
factories must implement. It ensures a consistent interface for processing
messages from different sources (Slack, Email, WhatsApp, etc.).

The factory pattern allows us to:
- Decouple message ingestion from processing logic
- Add new communication channels without modifying existing code
- Maintain consistent behavior across all integrations
"""

from abc import ABC, abstractmethod
from typing import Dict, Any, Callable, Optional
from dataclasses import dataclass
from datetime import datetime

from utils.logger import get_logger

logger = get_logger("factory")


@dataclass
class ProcessedMessage:
    """
    Standardized message format that all factories produce.
    
    This is the contract between factories and downstream processors
    (classification, storage, etc.).
    """
    
    # Identification
    message_id: str  # Unique identifier
    source_type: str  # "slack", "email", "whatsapp", etc.
    
    # Content
    aggregated_text: str  # Combined message content
    message_count: int  # Number of messages aggregated
    
    # Metadata
    channel_id: str
    channel_name: str
    sender_id: str
    sender_name: str
    sender_type: str  # "internal" or "external"
    
    # Timing
    first_message_timestamp: str
    last_message_timestamp: str
    processed_at: str
    
    # Context
    thread_id: Optional[str] = None
    raw_messages: Optional[list] = None  # Original messages for reference
    extra_metadata: Optional[Dict[str, Any]] = None


class BaseMessageFactory(ABC):
    """
    Abstract base class for all communication channel factories.
    
    Each factory is responsible for:
    1. Receiving raw messages from its channel
    2. Aggregating related messages (debouncing)
    3. Producing standardized ProcessedMessage objects
    4. Invoking callback when processing is complete
    
    The factory doesn't know or care what happens to the processed messages.
    It simply invokes the provided callback function.
    """
    
    def __init__(self, callback: Callable[[ProcessedMessage], None]):
        """
        Initialize the factory with a callback function.
        
        Args:
            callback: Function to call when messages are processed.
                     Signature: callback(processed_message: ProcessedMessage) -> None
        """
        self.callback = callback
        self.is_running = False
    
    @abstractmethod
    def ingest_message(self, raw_message: Dict[str, Any]) -> None:
        """
        Receive a raw message from the communication channel.
        
        This is the entry point for all messages. The factory will handle
        aggregation, debouncing, and eventually produce a ProcessedMessage.
        
        Args:
            raw_message: Raw message data from the channel (format varies by source)
        """
        pass
    
    @abstractmethod
    def start(self) -> None:
        """
        Start the factory and any background tasks (timers, cleanup, etc.).
        """
        pass
    
    @abstractmethod
    def stop(self) -> None:
        """
        Stop the factory and flush any pending messages.
        """
        pass
    
    @abstractmethod
    def get_stats(self) -> Dict[str, Any]:
        """
        Get statistics about the factory's operation.
        
        Returns:
            Dict with stats like messages_processed, active_buffers, etc.
        """
        pass
    
    def _invoke_callback(self, processed_message: ProcessedMessage) -> None:
        """
        Safely invoke the callback function.
        
        Args:
            processed_message: The processed message to pass to callback
        """
        try:
            logger.debug(f"Invoking callback for message {processed_message.message_id}")
            self.callback(processed_message)
        except Exception as e:
            # Log error but don't crash the factory
            logger.error(f"Error in callback: {e}", exc_info=True)
