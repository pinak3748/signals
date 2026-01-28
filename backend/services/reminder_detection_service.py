"""
Reminder Detection Service

Determines if a PM's message requires a reminder to be set.
Uses AI to analyze message content and context.
"""

from typing import Dict, Any, Optional, List
from services.ai_service import AIService
from services.pm_config_service import PMConfigService
from utils.logger import get_logger

logger = get_logger("reminder_detection")


class ReminderDetectionService:
    """
    Service for detecting if a PM message requires a reminder.
    
    Features:
    - Analyze PM messages to determine if reminder is needed
    - Extract addressed users from message
    - Determine reminder type (question, request, etc.)
    - Provide confidence scores for decisions
    """
    
    def __init__(self, ai_service: AIService, pm_config_service: PMConfigService):
        """
        Initialize the reminder detection service.
        
        Args:
            ai_service: AI service for message analysis
            pm_config_service: PM config service for PM identification
        """
        self.ai_service = ai_service
        self.pm_config = pm_config_service
        
        logger.info("Reminder detection service initialized")
    
    def should_create_reminder(
        self,
        message_text: str,
        sender_id: str,
        channel_context: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """
        Determine if a reminder should be created for this message.
        
        Args:
            message_text: The message content
            sender_id: User ID of the sender
            channel_context: Optional context about channel/thread
            
        Returns:
            Dictionary with decision:
            {
                "should_create_reminder": bool,
                "confidence": str,  # "high", "medium", "low"
                "reason": str,
                "message_type": str,  # "question", "request", "follow_up", etc.
                "addressed_users": List[str],  # User IDs mentioned in message
                "urgency": str,  # "high", "medium", "low"
            }
        """
        # Check if sender is a PM
        if not self.pm_config.is_pm_user(sender_id):
            return {
                "should_create_reminder": False,
                "confidence": "high",
                "reason": "Sender is not a PM",
                "message_type": "unknown",
                "addressed_users": [],
                "urgency": "low",
            }
        
        logger.info(f"Analyzing PM message from {sender_id} for reminder detection")
        
        # Use AI to analyze the message
        context = channel_context or {}
        
        try:
            ai_result = self.ai_service.check_if_needs_reminder(
                message_text=message_text,
                context=context
            )
            
            logger.info(
                f"AI reminder detection result: "
                f"needs_reminder={ai_result.get('needs_reminder')}, "
                f"confidence={ai_result.get('confidence')}, "
                f"type={ai_result.get('message_type')}"
            )
            
            return ai_result
            
        except Exception as e:
            logger.error(f"Error in reminder detection: {e}", exc_info=True)
            
            # Return safe default on error
            return {
                "should_create_reminder": False,
                "confidence": "low",
                "reason": f"Error during analysis: {str(e)}",
                "message_type": "error",
                "addressed_users": [],
                "urgency": "low",
            }
    
    def extract_addressed_users(self, message_text: str) -> List[str]:
        """
        Extract user IDs mentioned in the message.
        
        Args:
            message_text: Message content
            
        Returns:
            List of user IDs mentioned (e.g., ["U123", "U456"])
        """
        import re
        
        # Extract Slack user mentions (format: <@U123>)
        pattern = r'<@([A-Z0-9]+)>'
        matches = re.findall(pattern, message_text)
        
        return matches
    
    def get_stats(self) -> Dict[str, Any]:
        """
        Get service statistics.
        
        Returns:
            Dictionary with service stats
        """
        return {
            "service": "reminder_detection",
            "has_ai_service": self.ai_service is not None,
            "has_pm_config": self.pm_config is not None,
            "pm_count": len(self.pm_config.get_pm_user_ids()) if self.pm_config else 0,
        }
