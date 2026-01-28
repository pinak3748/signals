"""
Factories Package

This package provides factory pattern implementations for:
1. Communication channels (Slack, Email, WhatsApp, etc.)
2. Service creation using dependency injection

Message Factories:
- Ingesting raw messages from sources
- Aggregating related messages with debouncing
- Producing standardized ProcessedMessage objects

Service Factories:
- Creating services with explicit dependencies
- Validating dependencies before service creation
- Providing consistent initialization patterns
- Enabling easy testing through dependency injection
"""

# Core message factory interfaces (safe - no circular deps)
from .base_factory import BaseMessageFactory, ProcessedMessage
from .message_buffer import MessageBuffer, MessageBufferManager

# Service factories (safe - no circular deps)
from .base_service_factory import BaseServiceFactory
from .service_registry import ServiceRegistry, get_service_registry, reset_service_registry

# NOTE: SlackMessageFactory and EmailMessageFactory import from services,
# which creates circular dependency. Import them directly when needed:
#   from factories.slack_factory import SlackMessageFactory
# Same for service factories - import directly when needed to avoid circular deps:
#   from factories.pm_config_factory import PMConfigFactory

__all__ = [
    # Message factory interfaces
    "BaseMessageFactory",
    "ProcessedMessage",
    "MessageBuffer",
    "MessageBufferManager",
    # Service factory infrastructure
    "BaseServiceFactory",
    "ServiceRegistry",
    "get_service_registry",
    "reset_service_registry",
]

# Lazy imports to avoid circular dependencies
def __getattr__(name):
    """Lazy import to avoid circular dependencies."""
    if name == "SlackMessageFactory":
        from .slack_factory import SlackMessageFactory
        return SlackMessageFactory
    elif name == "EmailMessageFactory":
        from .email_factory import EmailMessageFactory
        return EmailMessageFactory
    elif name == "PMConfigFactory":
        from .pm_config_factory import PMConfigFactory
        return PMConfigFactory
    elif name == "ReminderDetectionFactory":
        from .reminder_detection_factory import ReminderDetectionFactory
        return ReminderDetectionFactory
    elif name == "ReminderServiceFactory":
        from .reminder_service_factory import ReminderServiceFactory
        return ReminderServiceFactory
    elif name == "ReplyDetectionFactory":
        from .reply_detection_factory import ReplyDetectionFactory
        return ReplyDetectionFactory
    elif name == "CeleryFactory":
        from .celery_factory import CeleryFactory
        return CeleryFactory
    raise AttributeError(f"module '{__name__}' has no attribute '{name}'")
