"""
Reminder Service

Manages the lifecycle of reminder signals for PM messages.
Creates, tracks, cancels, and fires reminders.
"""

import os
import uuid
from typing import Dict, Any, Optional, List
from datetime import datetime, timedelta
from factories.base_factory import ProcessedMessage
from models.signal import Signal, SignalStore
from services.pm_config_service import PMConfigService
from utils.logger import get_logger

logger = get_logger("reminder_service")


class ReminderService:
    """
    Service for managing PM message reminders.
    
    Features:
    - Create reminder signals for PM messages
    - Track active reminders
    - Check for replies to reminders
    - Cancel reminders when answered
    - Group multiple PM messages together
    - Get reminders due to fire
    """
    
    def __init__(
        self,
        signal_store: SignalStore,
        pm_config_service: PMConfigService,
        reminder_window_minutes: Optional[int] = None,
        ai_service: Optional[Any] = None
    ):
        """
        Initialize the reminder service.
        
        Args:
            signal_store: Signal store for managing signals
            pm_config_service: PM config service
            reminder_window_minutes: Minutes to wait before firing reminder
            ai_service: Optional AI service for generating follow-up messages
        """
        self.signal_store = signal_store
        self.pm_config = pm_config_service
        self.ai_service = ai_service
        
        # Get reminder window from env or use provided value
        if reminder_window_minutes is None:
            reminder_window_minutes = int(os.getenv("REMINDER_WINDOW_MINUTES", "15"))
        
        self.reminder_window_minutes = reminder_window_minutes
        
        logger.info(f"Reminder service initialized (window: {self.reminder_window_minutes} minutes)")
    
    def add_reminder_to_signal(
        self,
        signal: Signal,
        pm_message: ProcessedMessage,
        detection_result: Dict[str, Any],
        follow_up_message: Optional[str] = None
    ) -> Signal:
        """
        Add reminder metadata to an existing signal (instead of creating duplicate).
        
        Args:
            signal: The existing signal to update (required)
            pm_message: The processed PM message
            detection_result: Result from reminder detection service
            follow_up_message: Optional follow-up message to send when reminder fires
            
        Returns:
            Updated Signal
        """
        if not signal:
            raise ValueError("signal parameter is required")
        
        logger.info(f"Adding reminder to existing signal {signal.signal_id} from {pm_message.sender_name}")
        
        # Calculate reminder due time
        now = datetime.utcnow()
        due_time = now + timedelta(minutes=self.reminder_window_minutes)
        
        # Generate follow-up message if not provided and AI service is available
        if not follow_up_message and self.ai_service:
            try:
                context = {
                    "channel_name": pm_message.channel_name,
                    "time_elapsed": f"{self.reminder_window_minutes} minutes",
                    "project_name": signal.project_name or "",
                }
                follow_up_message = self.ai_service.generate_reminder_message(
                    original_message=pm_message.aggregated_text,
                    context=context
                )
                logger.info(f"Generated follow-up message: {follow_up_message[:100]}...")
            except Exception as e:
                logger.warning(f"Failed to generate follow-up message: {e}")
                follow_up_message = None
        
        # Build reminder metadata
        reminder_metadata = {
            "reminder_type": "pm_message",
            "original_message_ts": pm_message.last_message_timestamp,
            "addressed_users": detection_result.get("addressed_users", []),
            "reminder_due_at": due_time.isoformat(),
            "pm_user_id": pm_message.sender_id,
            "channel_id": pm_message.channel_id,
            "thread_id": pm_message.thread_id,
            "message_type": detection_result.get("message_type", "unknown"),
            "detection_confidence": detection_result.get("confidence", "medium"),
            "status": "pending",  # pending, fired, cancelled, completed
        }
        
        # Add follow-up message to metadata
        if follow_up_message:
            reminder_metadata["follow_up_message"] = follow_up_message
        
        # Merge with existing extra_metadata
        extra_metadata = signal.extra_metadata or {}
        extra_metadata.update(reminder_metadata)
        
        # Add "reminder" tag to existing tags (don't replace)
        tags = signal.tags or []
        if "reminder" not in tags:
            tags.append("reminder")
        
        # Update the signal
        updates = {
            "extra_metadata": extra_metadata,
            "tags": tags,
        }
        
        # Store follow-up message in draft_reply field for UI display
        if follow_up_message:
            updates["draft_reply"] = follow_up_message
        
        self.signal_store.update_signal(signal.signal_id, updates)
        
        # Get updated signal
        updated_signal = self.signal_store.get_signal_by_id(signal.signal_id)
        
        logger.info(
            f"✅ Reminder added to signal {signal.signal_id} "
            f"(due at {due_time.isoformat()}, follow-up: {'Yes' if follow_up_message else 'No'})"
        )
        
        return updated_signal or signal
    
    
    def get_active_reminders(self) -> List[Signal]:
        """
        Get all active reminder signals.
        
        Returns:
            List of active reminder signals
        """
        # Get all signals with "reminder" tag (singular, not plural)
        reminders = self.signal_store.get_signals(tags=["reminder"], status="active")
        
        print(f"Reminders: in reminder service {reminders}")
        # Filter to only pending/active reminders
        active_reminders = []
        for reminder in reminders:
            metadata = reminder.extra_metadata or {}
            status = metadata.get("status", "pending")
            
            if status in ["pending", "active"]:
                active_reminders.append(reminder)
        
        logger.debug(f"Found {len(active_reminders)} active reminders")
        return active_reminders
    
    def get_reminders_due_to_fire(self) -> List[Signal]:
        """
        Get reminders that are due to fire now.
        
        Returns:
            List of reminder signals due to fire
        """
        active_reminders = self.get_active_reminders()
        now = datetime.utcnow()
        
        due_reminders = []
        for reminder in active_reminders:
            metadata = reminder.extra_metadata or {}
            due_at_str = metadata.get("reminder_due_at")
            
            if not due_at_str:
                continue
            
            try:
                due_at = datetime.fromisoformat(due_at_str.replace('Z', '+00:00'))
                
                # Check if due time has passed
                if now >= due_at:
                    due_reminders.append(reminder)
            except Exception as e:
                logger.warning(f"Failed to parse due_at for reminder {reminder.signal_id}: {e}")
        
        logger.info(f"Found {len(due_reminders)} reminders due to fire")
        return due_reminders
    
    def cancel_reminder(self, signal_id: str, reason: str = "replied") -> bool:
        """
        Cancel a reminder signal.
        
        Args:
            signal_id: Signal ID to cancel
            reason: Reason for cancellation
            
        Returns:
            True if cancelled successfully, False otherwise
        """
        logger.info(f"Cancelling reminder {signal_id} (reason: {reason})")
        
        try:
            # Get the signal
            signal = self.signal_store.get_signal_by_id(signal_id)
            if not signal:
                logger.warning(f"Reminder {signal_id} not found")
                return False
            
            # Update metadata
            metadata = signal.extra_metadata or {}
            metadata["status"] = "cancelled"
            metadata["cancellation_reason"] = reason
            metadata["cancelled_at"] = datetime.utcnow().isoformat()
            
            # Update signal
            self.signal_store.update_signal(
                signal_id,
                {
                    "extra_metadata": metadata,
                    "status": "done"  # Mark signal as done
                }
            )
            
            logger.info(f"✅ Reminder {signal_id} cancelled")
            return True
            
        except Exception as e:
            logger.error(f"Failed to cancel reminder {signal_id}: {e}", exc_info=True)
            return False
    
    def mark_reminder_fired(self, signal_id: str) -> bool:
        """
        Mark a reminder as fired.
        
        Args:
            signal_id: Signal ID
            
        Returns:
            True if marked successfully, False otherwise
        """
        logger.info(f"Marking reminder {signal_id} as fired")
        
        try:
            # Get the signal
            signal = self.signal_store.get_signal_by_id(signal_id)
            if not signal:
                logger.warning(f"Reminder {signal_id} not found")
                return False
            
            # Update metadata
            metadata = signal.extra_metadata or {}
            metadata["status"] = "fired"
            metadata["fired_at"] = datetime.utcnow().isoformat()
            
            # Update signal
            self.signal_store.update_signal(
                signal_id,
                {
                    "extra_metadata": metadata,
                    "status": "done"  # Mark signal as done
                }
            )
            
            logger.info(f"✅ Reminder {signal_id} marked as fired")
            return True
            
        except Exception as e:
            logger.error(f"Failed to mark reminder as fired {signal_id}: {e}", exc_info=True)
            return False
    
    def group_pm_messages(self, messages: List[ProcessedMessage]) -> Optional[ProcessedMessage]:
        """
        Group multiple PM messages in the same thread/channel together.
        
        Args:
            messages: List of PM messages to group
            
        Returns:
            Single grouped ProcessedMessage or None if empty list
        """
        if not messages:
            return None
        
        if len(messages) == 1:
            return messages[0]
        
        logger.info(f"Grouping {len(messages)} PM messages together")
        
        # Sort by timestamp
        sorted_messages = sorted(messages, key=lambda m: m.first_message_timestamp)
        
        # Combine texts
        combined_text = "\n\n".join([m.aggregated_text for m in sorted_messages])
        
        # Use first message as base
        base = sorted_messages[0]
        
        # Create grouped message
        grouped = ProcessedMessage(
            message_id=str(uuid.uuid4()),
            source_type=base.source_type,
            aggregated_text=combined_text,
            message_count=sum(m.message_count for m in sorted_messages),
            channel_id=base.channel_id,
            channel_name=base.channel_name,
            sender_id=base.sender_id,
            sender_name=base.sender_name,
            sender_type=base.sender_type,
            first_message_timestamp=sorted_messages[0].first_message_timestamp,
            last_message_timestamp=sorted_messages[-1].last_message_timestamp,
            processed_at=datetime.utcnow().isoformat(),
            thread_id=base.thread_id,
            raw_messages=[m.raw_messages for m in sorted_messages if m.raw_messages],
            extra_metadata={"grouped_message_count": len(messages)}
        )
        
        logger.info(f"✅ Grouped {len(messages)} PM messages into one")
        return grouped
    
    def check_for_reply(self, reminder_signal: Signal) -> bool:
        """
        Check if a reply has been received for a reminder.
        
        This is a placeholder - actual implementation would check Slack API
        for new messages in the thread/channel since the PM's message.
        
        Args:
            reminder_signal: The reminder signal to check
            
        Returns:
            True if reply detected, False otherwise
        """
        # TODO: Implement actual reply detection via Slack API
        # For now, return False as this will be handled by reply detection service
        return False
    
    def get_stats(self) -> Dict[str, Any]:
        """
        Get service statistics.
        
        Returns:
            Dictionary with service stats
        """
        active_reminders = self.get_active_reminders()
        due_reminders = self.get_reminders_due_to_fire()
        
        return {
            "service": "reminder_service",
            "reminder_window_minutes": self.reminder_window_minutes,
            "active_reminders": len(active_reminders),
            "due_reminders": len(due_reminders),
            "pm_count": len(self.pm_config.get_pm_user_ids()),
        }
