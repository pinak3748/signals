"""
Reply Detection Service

Detects when replies are received for PM reminder messages.
Determines if replies answer the original question and if follow-up is needed.
"""

import json
import uuid
from typing import Dict, Any, Optional, List
from datetime import datetime
from factories.base_factory import ProcessedMessage
from models.signal import Signal, SignalStore
from services.ai_service import AIService
from utils.logger import get_logger

logger = get_logger("reply_detection")


class ReplyDetectionService:
    """
    Service for detecting replies to PM messages and determining follow-up needs.
    
    Features:
    - Check if a message is a reply to a PM reminder
    - Use AI to determine if reply answers the question
    - Generate follow-up signals when needed
    - Link follow-ups to original reminders
    """
    
    def __init__(
        self,
        ai_service: AIService,
        signal_store: SignalStore
    ):
        """
        Initialize the reply detection service.
        
        Args:
            ai_service: AI service for analyzing replies
            signal_store: Signal store for managing signals
        """
        self.ai_service = ai_service
        self.signal_store = signal_store
        
        logger.info("Reply detection service initialized")
    
    def check_if_reply_answers(
        self,
        message: ProcessedMessage,
        reminder_signal: Signal
    ) -> bool:
        """
        Check if a message answers the PM's original question.
        
        Args:
            message: The reply message
            reminder_signal: The original reminder signal
            
        Returns:
            True if reply adequately answers the question, False otherwise
        """
        logger.info(f"Checking if message answers reminder {reminder_signal.signal_id}")
        
        # Get original PM message
        original_message = reminder_signal.aggregated_text
        reply_message = message.aggregated_text
        
        # Use AI to determine if reply answers the question
        prompt = f"""Original PM question/request:
"{original_message}"

Reply received:
"{reply_message}"

Does this reply adequately answer the PM's question or address their request?
Respond with JSON only in this format:
{{
  "answers_question": true/false,
  "confidence": "high/medium/low",
  "reason": "brief explanation"
}}"""
        
        system_prompt = """You are an AI assistant that determines if a reply adequately answers a PM's question or request.

Consider:
- Does the reply directly address what was asked?
- Is it a meaningful response (not just "ok" or "will check")?
- Does it provide information, confirmation, or next steps?

Be lenient - if the reply shows they're working on it or provides partial information, that's often sufficient."""
        
        try:
            response = self.ai_service._call_ollama(prompt, system_prompt=system_prompt)
            json_str = self.ai_service._extract_json(response)
            result = json.loads(json_str)
            
            if not result:
                logger.warning("Failed to parse reply analysis, defaulting to True")
                return True  # Be lenient on parse failure
            
            answers = result.get("answers_question", True)
            confidence = result.get("confidence", "medium")
            reason = result.get("reason", "")
            
            logger.info(
                f"Reply analysis: answers={answers}, "
                f"confidence={confidence}, reason={reason}"
            )
            
            return answers
            
        except Exception as e:
            logger.error(f"Error checking if reply answers: {e}", exc_info=True)
            # On error, assume it answers to avoid false positives
            return True
    
    def detect_follow_up_needed(
        self,
        reply: ProcessedMessage,
        original_reminder: Signal
    ) -> Optional[Dict[str, Any]]:
        """
        Detect if a follow-up question is needed based on the reply.
        
        Args:
            reply: The reply message
            original_reminder: The original reminder signal
            
        Returns:
            Dictionary with follow-up details if needed, None otherwise
            {
                "follow_up_question": str,
                "confidence": str,
                "reason": str
            }
        """
        logger.info(f"Checking if follow-up needed for reminder {original_reminder.signal_id}")
        
        original_message = original_reminder.aggregated_text
        reply_message = reply.aggregated_text
        
        # Get project context if available
        project_name = original_reminder.project_name or ""
        
        prompt = f"""Project: {project_name}

Original PM question/request:
"{original_message}"

Reply received:
"{reply_message}"

Based on the reply, does the PM need to ask a follow-up question?
Consider:
- Is the reply complete or missing details?
- Are there blockers mentioned that need addressing?
- Is clarification needed?

If a follow-up is needed, suggest a specific follow-up question.

Respond with JSON only:
{{
  "needs_follow_up": true/false,
  "follow_up_question": "suggested question or null",
  "confidence": "high/medium/low",
  "reason": "brief explanation"
}}"""
        
        system_prompt = """You are an AI assistant that determines if follow-up questions are needed after receiving replies.

Be conservative - only suggest follow-ups if:
- The reply is incomplete or vague
- There are blockers that need addressing
- Clarification is genuinely needed for progress

Don't suggest follow-ups for:
- Complete answers
- Acknowledgments that work is being done
- Answers that provide next steps"""
        
        try:
            response = self.ai_service._call_ollama(prompt, system_prompt=system_prompt)
            json_str = self.ai_service._extract_json(response)
            result = json.loads(json_str)
            
            if not result:
                logger.warning("Failed to parse follow-up detection")
                return None
            
            needs_follow_up = result.get("needs_follow_up", False)
            
            if not needs_follow_up:
                logger.info("No follow-up needed")
                return None
            
            follow_up_question = result.get("follow_up_question")
            confidence = result.get("confidence", "medium")
            reason = result.get("reason", "")
            
            logger.info(f"Follow-up suggested: {follow_up_question}")
            
            return {
                "follow_up_question": follow_up_question,
                "confidence": confidence,
                "reason": reason
            }
            
        except Exception as e:
            logger.error(f"Error detecting follow-up need: {e}", exc_info=True)
            return None
    
    def create_follow_up_signal(
        self,
        follow_up_data: Dict[str, Any],
        original_reminder: Signal,
        reply_message: ProcessedMessage
    ) -> Signal:
        """
        Create a follow-up signal.
        
        Args:
            follow_up_data: Follow-up data from detection
            original_reminder: Original reminder signal
            reply_message: The reply that triggered follow-up
            
        Returns:
            Created follow-up Signal
        """
        logger.info(f"Creating follow-up signal for reminder {original_reminder.signal_id}")
        
        follow_up_question = follow_up_data.get("follow_up_question", "Follow-up needed")
        
        # Build follow-up metadata
        follow_up_metadata = {
            "follow_up_type": "pm_follow_up",
            "original_signal_id": original_reminder.signal_id,
            "original_message": original_reminder.aggregated_text,
            "reply_message": reply_message.aggregated_text,
            "detection_confidence": follow_up_data.get("confidence", "medium"),
            "detection_reason": follow_up_data.get("reason", ""),
        }
        
        # Create signal
        signal = Signal(
            signal_id=str(uuid.uuid4()),
            source_type=original_reminder.source_type,
            aggregated_text=follow_up_question,
            message_count=1,
            channel_id=original_reminder.channel_id,
            channel_name=original_reminder.channel_name,
            sender_id=original_reminder.sender_id,  # PM who sent original
            sender_name=original_reminder.sender_name,
            sender_type=original_reminder.sender_type,
            first_message_timestamp=reply_message.last_message_timestamp,
            last_message_timestamp=reply_message.last_message_timestamp,
            created_at=datetime.utcnow().isoformat(),
            priority="medium",
            needs_reply=False,
            thread_id=original_reminder.thread_id,
            project_name=original_reminder.project_name,
            tags=["follow-up"],  # Tag for easy filtering
            extra_metadata=follow_up_metadata,
            message_type="follow_up",
            sentiment="neutral",
        )
        
        # Store the signal
        self.signal_store.add_signal(signal)
        
        logger.info(f"✅ Follow-up signal created: {signal.signal_id}")
        
        return signal
    
    def find_active_reminder_for_message(
        self,
        message: ProcessedMessage
    ) -> Optional[Signal]:
        """
        Find an active reminder that this message might be replying to.
        
        Args:
            message: The message to check
            
        Returns:
            Active reminder signal if found, None otherwise
        """
        # Get active reminders for this channel/thread
        active_reminders = self.signal_store.get_signals(
            tags=["reminders"],
            status="active"
        )
        
        # Filter by channel and thread
        matching_reminders = []
        for reminder in active_reminders:
            if reminder.channel_id == message.channel_id:
                # Check if in same thread or main channel
                if message.thread_id and reminder.thread_id:
                    if message.thread_id == reminder.thread_id:
                        matching_reminders.append(reminder)
                elif not message.thread_id and not reminder.thread_id:
                    matching_reminders.append(reminder)
        
        if not matching_reminders:
            return None
        
        # Return most recent reminder
        matching_reminders.sort(
            key=lambda r: r.created_at,
            reverse=True
        )
        
        return matching_reminders[0]
    
    def get_stats(self) -> Dict[str, Any]:
        """
        Get service statistics.
        
        Returns:
            Dictionary with service stats
        """
        return {
            "service": "reply_detection",
            "has_ai_service": self.ai_service is not None,
            "has_signal_store": self.signal_store is not None,
        }
