"""
AI Service for Message Classification and Task Extraction

Uses Ollama (local LLM) to classify messages and extract actionable tasks.
"""

import os
import json
import httpx
from typing import Dict, Any, Optional, List
from datetime import datetime

from utils.logger import get_logger

logger = get_logger("ai")


class AIService:
    """
    Service for interacting with Ollama to classify messages and extract tasks.
    """
    
    def __init__(
        self,
        base_url: Optional[str] = None,
        model: Optional[str] = None,
        timeout: Optional[int] = None,
    ):
        """
        Initialize the AI service.
        
        Args:
            base_url: Ollama API base URL (default: http://localhost:11434)
            model: Model name to use (default: llama3)
            timeout: Request timeout in seconds (default: 30)
        """
        self.base_url = base_url or os.getenv("OLLAMA_HOST", "http://localhost:11434")
        self.model = model or os.getenv("MODEL_NAME", "llama3:latest")
        self.timeout = timeout or int(os.getenv("MODEL_TIMEOUT_SECONDS", "30"))
        
        # Ensure base_url doesn't end with /
        if self.base_url.endswith("/"):
            self.base_url = self.base_url[:-1]
    
    def _call_ollama(self, prompt: str, system_prompt: Optional[str] = None) -> str:
        """
        Call Ollama API with a prompt.
        
        Args:
            prompt: User prompt
            system_prompt: Optional system prompt
            
        Returns:
            Response text from the model
        """
        url = f"{self.base_url}/api/generate"
        
        payload = {
            "model": self.model,
            "prompt": prompt,
            "stream": False,
        }
        
        if system_prompt:
            payload["system"] = system_prompt
        
        try:
            logger.debug(f"Calling Ollama API: {url} with model {self.model}")
            with httpx.Client(timeout=self.timeout) as client:
                response = client.post(url, json=payload)
                response.raise_for_status()
                result = response.json()
                response_text = result.get("response", "")
                logger.debug(f"Ollama response received: {len(response_text)} characters")
                return response_text
        except httpx.TimeoutException:
            logger.error(f"Ollama request timed out after {self.timeout}s")
            raise Exception(f"Ollama request timed out after {self.timeout}s")
        except httpx.HTTPStatusError as e:
            logger.error(f"Ollama API error: {e.response.status_code} - {e.response.text}")
            raise Exception(f"Ollama API error: {e.response.status_code} - {e.response.text}")
        except Exception as e:
            logger.error(f"Failed to call Ollama: {str(e)}", exc_info=True)
            raise Exception(f"Failed to call Ollama: {str(e)}")
    
    def should_create_signal(
        self,
        message_text: str,
        sender_type: str,
        has_thread_reply: bool = False,
        channel_name: Optional[str] = None,
        is_real_time: bool = False,
        has_full_context: bool = True,
        channel_tags: Optional[List[str]] = None,
        pm_has_replied: bool = False,
        has_files: bool = False,
        has_links: bool = False,
    ) -> Dict[str, Any]:
        """
        Determine if a signal should be created for this message.
        
        STRICT RULES - Only generate signals for truly actionable items.
        
        Rules for real-time signals (is_real_time=True):
        - If we don't have full context, ONLY create signal if:
          * It's CRITICAL urgency (deadlines, blockers, emergencies), OR
          * It's from external sender/channel and PM hasn't replied (<@U07MFBV0M7V>), OR
          * It has files/attachments AND requires action
        - If we have full context, use normal strict rules
        
        Rules for historical signals (is_real_time=False):
        - Use strict classification rules - filter out noise
        
        Args:
            message_text: The message content
            sender_type: "internal" or "external"
            has_thread_reply: Whether there's already a reply in the thread
            channel_name: Optional channel name for context
            is_real_time: Whether this is a real-time message (vs historical)
            has_full_context: Whether we have full thread/context available
            channel_tags: List of tags from channel name (e.g., ["ext", "mobile"])
            pm_has_replied: Whether PM has specifically replied to this message
            has_files: Whether message contains file attachments
            has_links: Whether message contains links/URLs
            
        Returns:
            Dictionary with decision:
            {
                "should_create_signal": bool,
                "needs_context": bool,  # Whether context fetch is recommended
                "confidence": str,  # "high", "medium", "low" - for context decision
                "reason": str,
                "message_type": str,
                "actionability": str,
                "sentiment": str,
                "urgency": str,
                "requires_reply": bool,
                "requires_task": bool,
            }
        """
        channel_tags = channel_tags or []
        is_external_channel = "ext" in channel_tags
        
        logger.debug(f"should_create_signal called: sender={sender_type}, is_real_time={is_real_time}, "
                    f"has_full_context={has_full_context}, channel={channel_name}, tags={channel_tags}")
        
        # Pre-filter: Check for obvious noise patterns (but never filter external channels)
        if self._is_noise_message(message_text, is_external_channel):
            logger.debug(f"Message filtered as noise: {message_text[:100]}...")
            return {
                "should_create_signal": False,
                "needs_context": False,
                "confidence": "high",
                "reason": "Message is noise/acknowledgment",
                "message_type": "irrelevant",
                "actionability": "none",
                "sentiment": "neutral",
                "urgency": "low",
                "requires_reply": False,
                "requires_task": False,
            }
        
        # Rule 0: ALWAYS create signal for external channel messages (ext-tagged)
        # External channel messages should never be ignored - they always need PM attention
        if is_external_channel:
            logger.debug(f"External channel message - always creating signal")
            classification = self.classify_message(
                message_text,
                sender_type,
                channel_name,
                is_real_time=is_real_time,
                has_full_context=has_full_context,
                has_files=has_files,
                has_links=has_links,
            )
            return {
                "should_create_signal": True,
                "needs_context": False,
                "confidence": "high",
                "reason": "External channel message - always requires attention",
                **classification,
            }
        
        # Rule 1: External sender messages (client messages)
        if sender_type == "external":
            logger.debug(f"Processing external sender message: pm_has_replied={pm_has_replied}, has_thread_reply={has_thread_reply}")
            if pm_has_replied or has_thread_reply:
                logger.debug("External message already replied to - skipping")
                return {
                    "should_create_signal": False,
                    "needs_context": False,
                    "confidence": "high",
                    "reason": "Client message already replied to",
                    "message_type": "information",
                    "actionability": "none",
                    "sentiment": "neutral",
                    "urgency": "low",
                    "requires_reply": False,
                    "requires_task": False,
                }
            else:
                # Client message without reply - classify first, then decide
                logger.debug("External message without reply - classifying...")
                classification = self.classify_message(
                    message_text, 
                    sender_type, 
                    channel_name,
                    is_real_time=is_real_time,
                    has_full_context=has_full_context,
                    has_files=has_files,
                    has_links=has_links,
                )
                
                logger.debug(f"External message classification: urgency={classification.get('urgency')}, "
                            f"actionability={classification.get('actionability')}, "
                            f"requires_reply={classification.get('requires_reply')}, "
                            f"requires_task={classification.get('requires_task')}")
                
                # Determine if context would help
                # Context needed if: medium urgency + unclear actionability + no full context
                needs_context = (
                    not has_full_context and
                    classification.get("urgency") == "medium" and
                    classification.get("actionability") not in ["action", "both"]
                )
                confidence = "high" if not needs_context else "medium"
                
                # Only create signal if it's actionable or urgent
                is_actionable = (
                    classification.get("urgency") in ["high", "critical"] or
                    classification.get("requires_reply") or
                    classification.get("requires_task") or
                    classification.get("actionability") in ["action", "both"]
                )
                
                logger.debug(f"External message decision: is_actionable={is_actionable}, needs_context={needs_context}")
                
                if is_actionable:
                    return {
                        "should_create_signal": True,
                        "needs_context": needs_context,
                        "confidence": confidence,
                        "reason": "Client message requires attention",
                        **classification,
                    }
                else:
                    return {
                        "should_create_signal": False,
                        "needs_context": needs_context,
                        "confidence": confidence,
                        "reason": "Client message is informational only",
                        **classification,
                    }
        
        # Rule 2: Real-time messages without full context - use AI reasoning
        if is_real_time and not has_full_context:
            logger.debug("Rule 2: Real-time message without full context - using AI reasoning")
            
            # Classify the message to understand what it's about
            classification = self.classify_message(
                message_text, 
                sender_type, 
                channel_name,
                is_real_time=True,
                has_full_context=False,
                has_files=has_files,
                has_links=has_links,
            )
            
            logger.debug(f"Real-time classification: urgency={classification.get('urgency')}, "
                        f"actionability={classification.get('actionability')}, "
                        f"requires_task={classification.get('requires_task')}, "
                        f"requires_reply={classification.get('requires_reply')}")
            
            # Use AI reasoning to decide - create signal if:
            # 1. High or critical urgency
            # 2. Requires action or reply
            # 3. External sender without reply
            is_urgent = classification.get("urgency") in ["high", "critical"]
            requires_attention = (
                classification.get("requires_task", False) or
                classification.get("requires_reply", False) or
                classification.get("actionability") in ["action", "both"]
            )
            is_external_unreplied = sender_type == "external" and not pm_has_replied
            
            should_create = is_urgent or requires_attention or is_external_unreplied
            
            logger.debug(f"Real-time checks: is_urgent={is_urgent}, requires_attention={requires_attention}, "
                        f"is_external_unreplied={is_external_unreplied}, should_create={should_create}")
            
            confidence = "high" if (is_urgent or is_external_unreplied) else "medium"
            
            return {
                "should_create_signal": should_create,
                "needs_context": not should_create,  # Context might help if we're not creating
                "confidence": confidence,
                "reason": "Real-time message requires attention" if should_create else "Real-time message does not require immediate attention",
                **classification,
            }
        
        # Rule 3: Normal processing (historical or real-time with full context)
        # Use AI reasoning to determine if signal is needed
        logger.debug("Rule 3: Normal processing (historical or real-time with full context)")
        classification = self.classify_message(
            message_text, 
            sender_type, 
            channel_name,
            is_real_time=is_real_time,
            has_full_context=has_full_context,
            has_files=has_files,
            has_links=has_links,
        )
        
        logger.debug(f"Normal processing classification: type={classification.get('message_type')}, "
                    f"urgency={classification.get('urgency')}, actionability={classification.get('actionability')}, "
                    f"requires_task={classification.get('requires_task')}, requires_reply={classification.get('requires_reply')}")
        
        # Only skip truly irrelevant messages (pure noise)
        if classification["message_type"] == "irrelevant":
            logger.debug(f"Message type 'irrelevant' - skipping")
            return {
                "should_create_signal": False,
                "needs_context": False,
                "confidence": "high",
                "reason": "Message is irrelevant/noise",
                **classification,
            }
        
        # For internal messages, use reasoning-based approach
        if sender_type == "internal":
            logger.debug("Processing internal message with reasoning")
            # Create signal if AI thinks it needs attention
            requires_attention = (
                classification["requires_task"] or 
                classification["requires_reply"] or
                classification["actionability"] in ["action", "both", "reply"] or
                classification.get("urgency") in ["high", "critical"]
            )
            
            # Also create for medium urgency if it's not just discussion
            is_meaningful = (
                classification.get("urgency") == "medium" and
                classification["message_type"] not in ["discussion", "information"]
            )
            
            should_create = requires_attention or is_meaningful
            
            logger.debug(f"Internal message checks: requires_attention={requires_attention}, "
                        f"is_meaningful={is_meaningful}, should_create={should_create}")
            
            return {
                "should_create_signal": should_create,
                "needs_context": False,
                "confidence": "high" if requires_attention else "medium",
                "reason": "Internal message needs attention" if should_create else "Internal message is routine/discussion",
                **classification,
            }
        
        # For external sender messages with full context
        logger.debug("Processing external sender message with full context")
        # More lenient for external senders - create signal unless clearly low priority
        requires_attention = (
            classification["requires_task"] or 
            classification["requires_reply"] or
            classification["actionability"] in ["action", "both", "reply"] or
            classification.get("urgency") in ["medium", "high", "critical"]
        )
        
        should_create = requires_attention
        
        logger.debug(f"External sender checks: requires_attention={requires_attention}, should_create={should_create}")
        
        return {
            "should_create_signal": should_create,
            "needs_context": False,
            "confidence": "high" if should_create else "medium",
            "reason": "External message requires attention" if should_create else "External message is low priority",
            **classification,
        }
    
    def _is_noise_message(self, message_text: str, is_external_channel: bool = False) -> bool:
        """
        Check if message is obvious noise/acknowledgment that shouldn't create signals.
        
        IMPORTANT: Never filter external channel messages - they always need attention.
        
        Examples of noise (internal only):
        - "ok", "thanks", "noted" - simple acknowledgments
        - "👍", "✅" - emoji reactions
        """
        # NEVER filter external channel messages
        if is_external_channel:
            return False
        
        message_lower = message_text.lower().strip()
        
        # Only filter very short acknowledgment messages for internal channels
        if len(message_lower) < 10:
            noise_patterns = [
                "ok", "okay", "thanks", "thank you", "noted", 
                "got it", "sure", "yep", "yes", "no", "👍", "✅", "👌"
            ]
            if any(pattern in message_lower for pattern in noise_patterns):
                return True
        
        return False
    
    def classify_message(
        self,
        message_text: str,
        sender_type: str,
        channel_name: Optional[str] = None,
        is_real_time: bool = False,
        has_full_context: bool = True,
        has_files: bool = False,
        has_links: bool = False,
    ) -> Dict[str, Any]:
        """
        Classify a message to determine its type, actionability, and priority.
        
        Args:
            message_text: The message content to classify
            sender_type: "internal" or "external"
            channel_name: Optional channel name for context
            is_real_time: Whether this is a real-time message
            has_full_context: Whether we have full context available
            
        Returns:
            Dictionary with classification results:
            {
                "message_type": "request" | "question" | "update" | "complaint" | etc.,
                "actionability": "action" | "reply" | "both" | "none",
                "sentiment": "positive" | "neutral" | "negative" | "frustrated",
                "urgency": "low" | "medium" | "high" | "critical",
                "requires_reply": bool,
                "requires_task": bool,
            }
        """
        # System prompt for message classification - reasoning-based approach
        system_prompt = """You are an AI assistant that helps project managers prioritize messages.
Your job is to REASON about whether a message needs the PM's attention.

Think about:
1. Is this something the PM should know about or look at?
2. Is there an implicit or explicit action, question, or request?
3. Could ignoring this cause issues or miss something important?
4. Is this a client/stakeholder communication that deserves acknowledgment?

Be HELPFUL, not restrictive. When in doubt, lean towards flagging for attention.
It's better to surface something that might be important than to miss it.

Guidelines:
- Questions (even simple ones) usually need a reply
- Requests (even vague like "can you check") deserve attention
- Status updates that affect the project are worth knowing about
- Only mark as "irrelevant" if it's truly noise (like "ok", "thanks", emoji reactions)

Urgency levels:
- critical: Production issues, deadlines today, blockers, emergencies
- high: Important requests, issues affecting work, client escalations
- medium: Regular requests, questions, updates that need attention
- low: FYI messages, routine updates, no action needed

Return ONLY valid JSON with no additional text, using this exact structure:
{
    "message_type": "one of: action_request, decision, update, question, complaint, bug_report, information, discussion, irrelevant",
    "actionability": "one of: action, reply, both, none",
    "sentiment": "one of: positive, neutral, negative, frustrated",
    "urgency": "one of: low, medium, high, critical",
    "requires_reply": true or false,
    "requires_task": true or false
}"""

        file_note = ""
        if has_files:
            file_note = "\n📎 This message contains file attachments."
        if has_links:
            file_note += "\n🔗 This message contains links/URLs."
        
        context_note = ""
        if is_real_time and not has_full_context:
            context_note = "\n(Note: This is a real-time message - we don't have full thread context yet.)"
        
        user_prompt = f"""Analyze this message from a {sender_type} sender{f' in channel {channel_name}' if channel_name else ''}:

"{message_text}"
{file_note}{context_note}

Think about whether this message needs the PM's attention:
- Does it contain a question, request, or action item?
- Is it something that could be important if ignored?
- Would a reasonable PM want to know about this?

Classify thoughtfully - help the PM catch what matters."""

        try:
            logger.debug(f"Classifying message from {sender_type} sender in channel {channel_name}")
            response = self._call_ollama(user_prompt, system_prompt)
            
            # Try to extract JSON from response
            json_str = self._extract_json(response)
            classification = json.loads(json_str)
            
            # Validate and normalize response
            result = self._validate_classification(classification)
            logger.debug(f"Classification result: {result}")
            return result
            
        except Exception as e:
            logger.warning(f"AI classification failed: {e}")
            # Return default classification on error
            return {
                "message_type": "information",
                "actionability": "none",
                "sentiment": "neutral",
                "urgency": "medium" if sender_type == "external" else "low",
                "requires_reply": sender_type == "external",
                "requires_task": False,
            }
    
    def classify_message_with_context(
        self,
        message_text: str,
        context_messages: str,
        sender_type: str,
        channel_name: Optional[str] = None,
        has_files: bool = False,
        has_links: bool = False,
    ) -> Dict[str, Any]:
        """
        Classify a message with conversation context from recent channel messages.
        
        The context messages are used ONLY for understanding the conversation flow.
        Only the NEW message (message_text) should be classified - context is for reference.
        
        Args:
            message_text: The NEW message content to classify
            context_messages: Formatted conversation history (from _format_context_for_ai)
            sender_type: "internal" or "external"
            channel_name: Optional channel name for context
            has_files: Whether message contains file attachments
            has_links: Whether message contains links/URLs
            
        Returns:
            Dictionary with classification results (same structure as classify_message)
        """
        system_prompt = """You are an AI assistant that helps project managers prioritize messages.
Your job is to REASON about whether a message needs the PM's attention.

IMPORTANT: You will be given conversation context and a NEW message to classify.
- Use the context to understand the conversation flow and background
- ONLY classify the NEW message (the last one provided)
- Context helps you understand if the new message is a follow-up, response, or new topic

Think about:
1. Is this something the PM should know about or look at?
2. Is there an implicit or explicit action, question, or request?
3. Could ignoring this cause issues or miss something important?
4. Does the context change the importance of this message?

Be HELPFUL, not restrictive. When in doubt, lean towards flagging for attention.

Urgency levels:
- critical: Production issues, deadlines today, blockers, emergencies
- high: Important requests, issues affecting work, client escalations
- medium: Regular requests, questions, updates that need attention
- low: FYI messages, routine updates, no action needed

Return ONLY valid JSON with no additional text, using this exact structure:
{
    "message_type": "one of: action_request, decision, update, question, complaint, bug_report, information, discussion, irrelevant",
    "actionability": "one of: action, reply, both, none",
    "sentiment": "one of: positive, neutral, negative, frustrated",
    "urgency": "one of: low, medium, high, critical",
    "requires_reply": true or false,
    "requires_task": true or false
}"""

        file_note = ""
        if has_files:
            file_note = "\n📎 This message contains file attachments."
        if has_links:
            file_note += "\n🔗 This message contains links/URLs."
        
        user_prompt = f"""Analyze this NEW message from a {sender_type} sender{f' in channel {channel_name}' if channel_name else ''}:

Recent conversation context:
{context_messages}

---
NEW MESSAGE TO CLASSIFY:
"{message_text}"
{file_note}

Use the context to understand the conversation, then classify ONLY the NEW message.
Think about whether this message needs the PM's attention and why."""

        try:
            logger.debug(f"Classifying message with context from {sender_type} sender in channel {channel_name}")
            response = self._call_ollama(user_prompt, system_prompt)
            
            # Try to extract JSON from response
            json_str = self._extract_json(response)
            classification = json.loads(json_str)
            
            # Validate and normalize response
            result = self._validate_classification(classification)
            logger.debug(f"Classification result with context: {result}")
            return result
            
        except Exception as e:
            logger.warning(f"AI classification with context failed: {e}")
            # Return default classification on error
            return {
                "message_type": "information",
                "actionability": "none",
                "sentiment": "neutral",
                "urgency": "medium" if sender_type == "external" else "low",
                "requires_reply": sender_type == "external",
                "requires_task": False,
            }
    
    def extract_tasks(
        self,
        message_text: str,
        context: Optional[Dict[str, Any]] = None,
    ) -> List[Dict[str, Any]]:
        """
        Extract actionable tasks from a message.
        
        Args:
            message_text: The message content
            context: Optional context (sender, channel, etc.)
            
        Returns:
            List of task dictionaries:
            [
                {
                    "title": "Task title",
                    "description": "Detailed description",
                    "priority": "high" | "medium" | "low",
                },
                ...
            ]
        """
        system_prompt = """You are an AI assistant that extracts actionable tasks from messages.
Return ONLY valid JSON array with no additional text, using this exact structure:
[
    {
        "title": "concise task title (max 50 chars)",
        "description": "detailed description of what needs to be done",
        "priority": "one of: high, medium, low"
    }
]

If no actionable tasks are found, return an empty array [].

Only extract tasks that are explicit or clearly implied. Do not create tasks from casual conversation."""

        context_str = ""
        if context:
            sender = context.get("sender_name", "unknown")
            channel = context.get("channel_name", "unknown")
            context_str = f"\nContext: From {sender} in {channel}"

        user_prompt = f"""Extract actionable tasks from this message:{context_str}

"{message_text}"

Return JSON array of tasks, or empty array if no tasks found."""

        try:
            logger.debug("Extracting tasks from message")
            response = self._call_ollama(user_prompt, system_prompt)
            
            # Try to extract JSON from response
            json_str = self._extract_json(response)
            tasks = json.loads(json_str)
            
            # Ensure it's a list
            if not isinstance(tasks, list):
                logger.warning("Task extraction returned non-list result")
                return []
            
            # Validate tasks
            validated_tasks = []
            for task in tasks:
                if isinstance(task, dict) and "title" in task:
                    validated_tasks.append({
                        "title": task.get("title", ""),
                        "description": task.get("description", ""),
                        "priority": task.get("priority", "medium"),
                    })
            
            logger.info(f"Extracted {len(validated_tasks)} tasks from message")
            return validated_tasks
            
        except Exception as e:
            logger.warning(f"AI task extraction failed: {e}")
            return []
    
    def generate_draft_reply(
        self,
        message_text: str,
        sender_name: str,
        sender_type: str,
        channel_name: Optional[str] = None,
        sentiment: Optional[str] = None,
        message_type: Optional[str] = None,
    ) -> Optional[str]:
        """
        Generate a brief, generic, human-sounding acknowledgment reply.
        
        Args:
            message_text: The original message content
            sender_name: Name of the message sender
            sender_type: "internal" or "external"
            channel_name: Optional channel name for context
            sentiment: Optional sentiment from classification
            message_type: Optional message type from classification
            
        Returns:
            Draft reply text or None if generation fails
        """
        system_prompt = """Generate a brief, casual PM-style acknowledgment reply.
Sound like a busy project manager - short, concise, using common abbreviations.

Your reply should be:
- Very short (3-10 words max)
- Use common PM abbreviations: "thx", "np", "lmk", "fyi", "tbd", "asap", "ty", "gtg", "brb"
- Casual and human - like texting a colleague
- Just acknowledge and say you'll handle it
- NO formal language or corporate speak

Good PM-style examples:
- "Thx, on it"
- "Got it, checking now"
- "Noted, will follow up"
- "Looking into it"
- "Thx for flagging, checking"
- "On it, will circle back"
- "Sure, checking"
- "Got it, lmk if anything else"
- "Thx, will review"
- "Noted, thanks"
- "On it"
- "Will check and get back"

For frustrated/negative sentiment, be slightly more empathetic but still casual:
- "Sorry about that, looking into it now"
- "Thx for letting me know, checking"
- "Got it, will fix asap"

Bad examples (too formal/long):
- "Thank you for your message, I will investigate this matter" (too formal)
- "I have received your request and will look into it" (robotic)
- "I'll fix the bug in the login page" (too specific)

Return ONLY the reply text, nothing else. Keep it super short and casual."""

        # Adjust tone based on sentiment
        tone_hint = ""
        if sentiment == "frustrated":
            tone_hint = "The sender seems frustrated - be slightly more empathetic in your acknowledgment."
        elif sentiment == "negative":
            tone_hint = "The sender has concerns - acknowledge with a touch of empathy."
        
        user_prompt = f"""Generate a brief PM-style acknowledgment reply to this message:

"{message_text}"

{tone_hint}

Keep it super short, casual, and use abbreviations. Sound like a busy PM texting - just acknowledge and say you'll handle it."""

        try:
            logger.debug(f"Generating draft reply for message from {sender_name}")
            response = self._call_ollama(user_prompt, system_prompt)
            
            # Clean up the response
            draft = response.strip()
            
            # Remove any markdown code blocks if present
            if draft.startswith("```") and draft.endswith("```"):
                draft = draft[3:-3].strip()
            
            # Remove common AI artifacts
            draft = draft.replace("[Your Name]", "").replace("[your name]", "")
            draft = draft.replace("Best regards,", "").replace("Best,", "")
            draft = draft.strip()
            
            if draft:
                logger.info(f"Generated draft reply ({len(draft)} chars)")
                return draft
            
            return None
            
        except Exception as e:
            logger.warning(f"AI draft reply generation failed: {e}")
            return None
    
    def _extract_json(self, text: str) -> str:
        """
        Extract JSON from model response.
        
        Handles cases where the model adds extra text around JSON.
        """
        # Try to find JSON object or array
        text = text.strip()
        
        # Find first { or [
        start_idx = -1
        for i, char in enumerate(text):
            if char in ["{", "["]:
                start_idx = i
                break
        
        if start_idx == -1:
            raise ValueError("No JSON found in response")
        
        # Find matching closing bracket
        open_char = text[start_idx]
        close_char = "}" if open_char == "{" else "]"
        
        depth = 0
        end_idx = -1
        for i in range(start_idx, len(text)):
            if text[i] == open_char:
                depth += 1
            elif text[i] == close_char:
                depth -= 1
                if depth == 0:
                    end_idx = i + 1
                    break
        
        if end_idx == -1:
            raise ValueError("Invalid JSON structure")
        
        return text[start_idx:end_idx]
    
    def _validate_classification(self, classification: Dict[str, Any]) -> Dict[str, Any]:
        """
        Validate and normalize classification response.
        """
        valid_types = ["action_request", "decision", "update", "question", "complaint", "bug_report", "information", "discussion", "irrelevant"]
        valid_actionability = ["action", "reply", "both", "none"]
        valid_sentiment = ["positive", "neutral", "negative", "frustrated"]
        valid_urgency = ["low", "medium", "high", "critical"]
        
        return {
            "message_type": classification.get("message_type", "information") if classification.get("message_type") in valid_types else "information",
            "actionability": classification.get("actionability", "none") if classification.get("actionability") in valid_actionability else "none",
            "sentiment": classification.get("sentiment", "neutral") if classification.get("sentiment") in valid_sentiment else "neutral",
            "urgency": classification.get("urgency", "medium") if classification.get("urgency") in valid_urgency else "medium",
            "requires_reply": bool(classification.get("requires_reply", False)),
            "requires_task": bool(classification.get("requires_task", False)),
        }
    
    def check_if_needs_reminder(
        self,
        message_text: str,
        context: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """
        Determine if a PM message requires a reminder to be set.
        
        Args:
            message_text: The message content
            context: Optional context about channel/thread
            
        Returns:
            Dictionary with decision:
            {
                "needs_reminder": bool,
                "confidence": str,  # "high", "medium", "low"
                "reason": str,
                "message_type": str,  # "question", "request", "follow_up", etc.
                "addressed_users": List[str],  # User IDs mentioned
                "urgency": str,  # "high", "medium", "low"
            }
        """
        context = context or {}
        channel_name = context.get("channel_name", "unknown")
        
        # Extract user mentions
        import re
        addressed_users = re.findall(r'<@([A-Z0-9]+)>', message_text)
        
        system_prompt = """You are an AI assistant that analyzes Project Manager messages to determine if they require follow-up reminders.

A message needs a reminder if it:
- Asks a question that requires a response
- Makes a request for action or information
- Mentions specific people expecting their response
- Has an implied expectation of follow-up

A message does NOT need a reminder if it:
- Is purely informational/status update
- Is a casual greeting with no action needed
- Already has a response in the thread
- Is an acknowledgment (thanks, ok, noted, etc.)

Analyze the message and respond ONLY with valid JSON in this exact format:
{
  "needs_reminder": true/false,
  "confidence": "high/medium/low",
  "reason": "brief explanation",
  "message_type": "question/request/follow_up/status_update/greeting",
  "urgency": "high/medium/low"
}"""
        
        prompt = f"""Channel: {channel_name}
Message: {message_text}

Determine if this PM message requires a reminder. Consider:
- Does it ask a question?
- Does it request action or information?
- Are specific users mentioned?
- Is there an expectation of response?

Respond with JSON only."""
        
        try:
            response = self._call_ollama(prompt, system_prompt=system_prompt)
            
            # Parse JSON response
            json_str = self._extract_json(response)
            result = json.loads(json_str)
            
            if not result:
                logger.warning("Failed to parse reminder check response, using safe defaults")
                return {
                    "needs_reminder": False,
                    "confidence": "low",
                    "reason": "Failed to parse AI response",
                    "message_type": "unknown",
                    "addressed_users": addressed_users,
                    "urgency": "low",
                }
            
            # Add addressed users and map to expected format
            result["addressed_users"] = addressed_users
            result["should_create_reminder"] = result.get("needs_reminder", False)
            
            # Validate and normalize fields
            valid_confidence = ["high", "medium", "low"]
            valid_types = ["question", "request", "follow_up", "status_update", "greeting", "unknown"]
            valid_urgency = ["high", "medium", "low"]
            
            result["confidence"] = result.get("confidence", "medium") if result.get("confidence") in valid_confidence else "medium"
            result["message_type"] = result.get("message_type", "unknown") if result.get("message_type") in valid_types else "unknown"
            result["urgency"] = result.get("urgency", "medium") if result.get("urgency") in valid_urgency else "medium"
            
            return result
            
        except Exception as e:
            logger.error(f"Error checking if reminder needed: {e}", exc_info=True)
            return {
                "needs_reminder": False,
                "should_create_reminder": False,
                "confidence": "low",
                "reason": f"Error: {str(e)}",
                "message_type": "error",
                "addressed_users": addressed_users,
                "urgency": "low",
            }
    
    def generate_reminder_message(
        self,
        original_message: str,
        context: Optional[Dict[str, Any]] = None
    ) -> str:
        """
        Generate a contextual reminder message based on the original PM message.
        
        Args:
            original_message: The original PM message that needs follow-up
            context: Optional context (channel, time elapsed, etc.)
            
        Returns:
            Generated reminder message text
        """
        context = context or {}
        channel_name = context.get("channel_name", "")
        time_elapsed = context.get("time_elapsed", "15 minutes")
        
        system_prompt = """You write short, casual reminder messages for Slack.

Generate a reminder that:
* References the original message/request
* Sounds friendly and collaborative
* Encourages a reply without pressure
* Uses simple language

Limit to 1–2 sentences. No greetings unless they exist in the original message."""
        
        prompt = f"""Original PM message: "{original_message}"
Time since message: {time_elapsed}
Channel: {channel_name}

Generate a brief reminder message to follow up on this."""
        
        try:
            response = self._call_ollama(prompt, system_prompt=system_prompt)
            
            # Clean up the response
            reminder = response.strip()
            
            # Remove quotes if AI wrapped the message in them
            if reminder.startswith('"') and reminder.endswith('"'):
                reminder = reminder[1:-1]
            
            logger.info(f"Generated reminder message: {reminder[:100]}...")
            return reminder
            
        except Exception as e:
            logger.error(f"Error generating reminder message: {e}", exc_info=True)
            
            # Fallback generic reminder
            return "Just checking in on this. Any updates?"
    
    def test_connection(self) -> bool:
        """
        Test connection to Ollama.
        
        Returns:
            True if connection successful, False otherwise
        """
        try:
            logger.info(f"Testing Ollama connection at {self.base_url} with model {self.model}")
            response = self._call_ollama("Say 'OK' if you can read this.")
            success = "OK" in response.upper() or len(response) > 0
            if success:
                logger.info("✅ Ollama connection test successful")
            else:
                logger.warning("Ollama connection test returned unexpected response")
            return success
        except Exception as e:
            logger.error(f"❌ Ollama connection test failed: {e}")
            return False
