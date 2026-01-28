"""
Communication Channel Factories

This package provides factory pattern implementations for different
communication channels (Slack, Email, WhatsApp, etc.).

Each factory is responsible for:
- Ingesting raw messages from its source
- Aggregating related messages with debouncing
- Producing standardized ProcessedMessage objects
- Remaining agnostic to downstream processing

Usage:
    from factories import SlackMessageFactory, ProcessedMessage
    
    def handle_processed_message(msg: ProcessedMessage):
        # Do something with the processed message
        print(f"Got message from {msg.sender_name}: {msg.aggregated_text}")
    
    # Create factory
    factory = SlackMessageFactory(callback=handle_processed_message)
    factory.start()
    
    # Ingest messages
    factory.ingest_message(raw_slack_message)
    
    # Stop when done
    factory.stop()
"""

from .base_factory import BaseMessageFactory, ProcessedMessage
from .message_buffer import MessageBuffer, MessageBufferManager
from .slack_factory import SlackMessageFactory
from .email_factory import EmailMessageFactory

__all__ = [
    "BaseMessageFactory",
    "ProcessedMessage",
    "MessageBuffer",
    "MessageBufferManager",
    "SlackMessageFactory",
    "EmailMessageFactory",
]
