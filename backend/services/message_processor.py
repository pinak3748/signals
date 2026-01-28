"""
Message Processor Service

Connects SlackRealtimeListener to SlackMessageFactory and processes
messages through the entire pipeline.
"""

from typing import Optional, List, Dict, Any
import asyncio
import os
from datetime import datetime, timedelta
import time

from factories.base_factory import ProcessedMessage
from factories.slack_factory import SlackMessageFactory
from factories.email_factory import EmailMessageFactory
from config import load_external_identifiers, load_email_config
from slack_realtime_listener import SlackRealtimeListener
from models.signal import Signal, SignalStore
from models.email_tracker import EmailTracker
from services.ai_service import AIService
from services.historical_message_fetcher import HistoricalMessageFetcher
from services.gmail_client import GmailClient
from services.email_poller import EmailPoller
from services.user_mention_resolver import UserMentionResolver
from utils.channel_parser import parse_channel_name
from utils.logger import get_logger

logger = get_logger("processor")


class MessageProcessorService:
    """
    Service that connects SlackRealtimeListener to SlackMessageFactory.
    
    Pipeline:
    1. SlackRealtimeListener receives messages via Socket Mode
    2. Messages are stored in JSONL (optional)
    3. Messages are sent to SlackMessageFactory
    4. Factory aggregates and debounces messages
    5. Processed messages are converted to Signals
    6. Signals are stored and made available via API
    """
    
    def __init__(
        self,
        app_token: Optional[str] = None,
        bot_token: Optional[str] = None,
        filter_channels: Optional[list] = None,
        store_jsonl: bool = True,
        enable_email: bool = True,
    ):
        """
        Initialize the message processor service.
        
        Args:
            app_token: Slack App-Level Token (xapp-...)
            bot_token: Slack Bot Token (xoxb-...)
            filter_channels: Optional list of channel IDs to monitor
            store_jsonl: Whether to store raw messages in JSONL file
            enable_email: Whether to enable email processing (default: True)
        """
        # Load config
        self.config = load_external_identifiers()
        
        # Initialize signal store
        self.signal_store = SignalStore()
        
        # Initialize AI service for classification
        self.ai_service = AIService()
        
        # Create listener
        self.listener = SlackRealtimeListener(
            app_token=app_token,
            bot_token=bot_token,
            output_file="slack_messages.jsonl" if store_jsonl else None,
            filter_channels=filter_channels,
        )
        
        # Initialize user mention resolver (shared instance)
        web_client = self.listener.web_client if hasattr(self.listener, 'web_client') else None
        self.mention_resolver = UserMentionResolver(web_client=web_client) if web_client else None
        
        # Create Slack factory with web_client for mention resolution
        self.factory = SlackMessageFactory(
            callback=self.handle_processed_message,
            external_user_ids=self.config["external_user_ids"],
            external_domains=self.config["external_domains"],
            web_client=web_client,
        )
        
        # Hook into listener's message processing
        self._hook_listener()
        
        # Initialize historical message fetcher
        self.historical_fetcher = HistoricalMessageFetcher(bot_token=bot_token)
        
        # Context cache for channel messages (5-minute TTL)
        self._context_cache: Dict[str, Dict[str, Any]] = {}
        self._context_cache_ttl = 300  # 5 minutes in seconds
        
        # Initialize RAG services for context retrieval
        self._embedding_service = None
        self._rag_service = None
        self._init_rag_services()
        
        # Email components (optional)
        self.email_factory: Optional[EmailMessageFactory] = None
        self.email_poller: Optional[EmailPoller] = None
        self.email_tracker: Optional[EmailTracker] = None
        
        if enable_email:
            try:
                self._init_email_components()
            except Exception as e:
                logger.warning(f"Could not initialize email components: {e}")
                logger.warning("Email processing will be disabled")
                enable_email = False
        
        # PM Reminder services (using factory pattern)
        self.pm_config = None
        self.reminder_detection = None
        self.reminder_service = None
        self.reply_detection = None
        self._init_reminder_services()
        
        self.is_running = False
    
    def _hook_listener(self):
        """Add factory processing to listener."""
        original_process = self.listener._process_message
        
        def new_process(event_data):
            """Enhanced process that sends to both JSONL and factory."""
            # Original behavior (store to jsonl, print)
            original_process(event_data)
            
            # Build message record for factory
            channel_id = event_data.get("channel", "")
            user_id = event_data.get("user", "")
            
            if channel_id and user_id:
                user_info = self.listener._get_user_info(user_id)
                channel_info = self.listener._get_channel_info(channel_id)
                
                # Replace user mentions in message text
                message_text = event_data.get("text", "")
                if self.mention_resolver and message_text:
                    message_text = self.mention_resolver.replace_mentions(message_text)
                
                message_record = {
                    "channel": channel_info,
                    "user": user_info,
                    "text": message_text,
                    "slack_timestamp": event_data.get("ts"),
                    "timestamp": datetime.utcnow().isoformat(),
                    "thread_ts": event_data.get("thread_ts"),
                    "subtype": event_data.get("subtype"),
                }
                
                # Send to factory
                self.factory.ingest_message(message_record)
        
        self.listener._process_message = new_process
    
    def _init_reminder_services(self) -> None:
        """Initialize PM reminder services using factory pattern."""
        try:
            from factories.pm_config_factory import PMConfigFactory
            from factories.reminder_detection_factory import ReminderDetectionFactory
            from factories.reminder_service_factory import ReminderServiceFactory
            from factories.reply_detection_factory import ReplyDetectionFactory
            
            logger.info("🔌 Initializing PM reminder services...")
            
            # Create PM config service
            pm_config_factory = PMConfigFactory()
            self.pm_config = pm_config_factory.create()
            
            if not self.pm_config.has_pms_configured():
                logger.info("No PMs configured - PM reminder system disabled")
                return
            
            # Create reminder detection service
            reminder_detection_factory = ReminderDetectionFactory(
                ai_service=self.ai_service,
                pm_config=self.pm_config
            )
            self.reminder_detection = reminder_detection_factory.create()
            
            # Create reminder service (with AI service for follow-up message generation)
            reminder_service_factory = ReminderServiceFactory(
                signal_store=self.signal_store,
                pm_config=self.pm_config,
                ai_service=self.ai_service
            )
            self.reminder_service = reminder_service_factory.create()
            
            # Create reply detection service
            reply_detection_factory = ReplyDetectionFactory(
                ai_service=self.ai_service,
                signal_store=self.signal_store
            )
            self.reply_detection = reply_detection_factory.create()
            
            logger.info("✅ PM reminder services initialized successfully")
            
        except ImportError as e:
            logger.warning(f"⚠️  PM reminder services not available: {e}")
            logger.warning("PM reminders will be disabled")
        except Exception as e:
            logger.error(f"❌ Failed to initialize PM reminder services: {e}", exc_info=True)
            logger.warning("Continuing without PM reminder system")
    
    def _init_rag_services(self) -> None:
        """Initialize RAG services for context-aware processing."""
        try:
            from services.embedding_service import EmbeddingService
            from services.rag_service import RAGService
            
            logger.info("🔌 Initializing RAG services for context retrieval...")
            
            # Initialize services
            self._embedding_service = EmbeddingService()
            self._rag_service = RAGService()
            
            if self._rag_service and self._rag_service.enabled:
                logger.info("✅ RAG services initialized for context retrieval")
            else:
                logger.info("RAG service is disabled, context fetching will use fallback")
                
        except ImportError as e:
            logger.warning(f"⚠️  RAG services not available: {e}")
            logger.warning("Context fetching will use fallback method")
            self._embedding_service = None
            self._rag_service = None
        except Exception as e:
            logger.error(f"❌ Failed to initialize RAG services: {e}", exc_info=True)
            logger.warning("Context fetching will use fallback method")
            self._embedding_service = None
            self._rag_service = None
    
    def _init_email_components(self) -> None:
        """Initialize email processing components."""
        # Load email config
        email_config = load_email_config()
        monitored_addresses = email_config.get("monitored_email_addresses", [])
        
        if not monitored_addresses:
            logger.warning("No monitored email addresses configured, skipping email setup")
            return
        
        # Initialize email tracker
        self.email_tracker = EmailTracker()
        
        # Initialize Gmail client
        gmail_client = GmailClient()
        
        # Create email factory
        self.email_factory = EmailMessageFactory(
            callback=self.handle_processed_message,
            external_domains=self.config["external_domains"],
            monitored_addresses=monitored_addresses,
        )
        
        # Create email poller
        self.email_poller = EmailPoller(
            gmail_client=gmail_client,
            email_factory=self.email_factory,
            email_tracker=self.email_tracker,
            monitored_addresses=monitored_addresses,
            poll_interval_minutes=5,
            historical_days=7,
        )
        
        logger.info("✅ Email components initialized")
    
    def _check_thread_has_reply(self, channel_id: str, thread_ts: str) -> bool:
        """
        Check if a thread has any replies.
        
        Args:
            channel_id: Slack channel ID
            thread_ts: Thread timestamp (parent message timestamp)
            
        Returns:
            True if thread has replies, False otherwise
        """
        if not thread_ts:
            return False
        
        try:
            # Get thread replies using Slack API
            response = self.listener.web_client.conversations_replies(
                channel=channel_id,
                ts=thread_ts,
                limit=100,
            )
            
            if response["ok"]:
                messages = response.get("messages", [])
                # If there are more than 1 message, there are replies
                # (first message is the parent)
                return len(messages) > 1
            
        except Exception as e:
            logger.warning(f"Could not check thread replies: {e}")
            # On error, assume no reply (safer to create signal)
            return False
        
        return False
    
    def _find_existing_reminder(
        self,
        channel_id: str,
        thread_id: Optional[str],
        pm_user_id: str
    ) -> Optional[Signal]:
        """
        Find existing reminder signal for the same channel/thread within the reminder window.
        
        Args:
            channel_id: Channel ID
            thread_id: Thread ID (if in thread)
            pm_user_id: PM user ID
            
        Returns:
            Existing reminder signal if found, None otherwise
        """
        try:
            # Get all signals with reminder tag in this channel
            signals = self.signal_store.get_signals(
                tags=["reminder"],
                status="active",
                limit=100
            )
            
            now = datetime.utcnow()
            reminder_window = timedelta(minutes=int(os.getenv("REMINDER_WINDOW_MINUTES", "15")))
            
            for sig in signals:
                # Check if same channel
                if sig.channel_id != channel_id:
                    continue
                
                # Check if same thread (or both are main channel messages)
                if (sig.thread_id or "") != (thread_id or ""):
                    continue
                
                # Check if from same PM
                metadata = sig.extra_metadata or {}
                reminder_pm_id = metadata.get("pm_user_id")
                if reminder_pm_id != pm_user_id:
                    continue
                
                # Check if within reminder window
                signal_time = datetime.fromisoformat(sig.created_at.replace('Z', '+00:00'))
                time_diff = now - signal_time
                
                if time_diff <= reminder_window:
                    # Check if reminder is still pending
                    reminder_status = metadata.get("status", "pending")
                    if reminder_status in ["pending", "active"]:
                        logger.debug(f"Found existing reminder {sig.signal_id} within window")
                        return sig
            
            return None
            
        except Exception as e:
            logger.warning(f"Error finding existing reminder: {e}")
            return None
    
    def _check_pm_has_replied(self, channel_id: str, thread_ts: Optional[str] = None, pm_user_id: Optional[str] = None) -> bool:
        """
        Check if PM has specifically replied to a message.
        
        Args:
            channel_id: Slack channel ID
            thread_ts: Thread timestamp (if in a thread) or message timestamp
            pm_user_id: PM user ID to check for replies
            
        Returns:
            True if PM has replied, False otherwise
        """
        if not pm_user_id:
            # If no PM user ID configured, fall back to checking any reply
            if thread_ts:
                return self._check_thread_has_reply(channel_id, thread_ts)
            return False
        
        try:
            # If in a thread, check thread replies
            if thread_ts:
                response = self.listener.web_client.conversations_replies(
                    channel=channel_id,
                    ts=thread_ts,
                    limit=100,
                )
                
                if response["ok"]:
                    messages = response.get("messages", [])
                    # Check if any reply is from PM (skip first message as it's the parent)
                    for msg in messages[1:]:
                        if msg.get("user") == pm_user_id:
                            return True
            else:
                # For main channel messages, check recent messages in channel
                # This is a simplified check - in practice, you might want to check
                # if PM replied after this specific message timestamp
                response = self.listener.web_client.conversations_history(
                    channel=channel_id,
                    limit=20,
                )
                
                if response["ok"]:
                    messages = response.get("messages", [])
                    # Check if any recent message is from PM
                    for msg in messages:
                        if msg.get("user") == pm_user_id:
                            return True
            
        except Exception as e:
            logger.warning(f"Could not check PM reply: {e}")
            # On error, assume no reply (safer to create signal)
            return False
        
        return False
    
    def _has_full_context(self, msg: ProcessedMessage) -> bool:
        """
        Determine if we have full context for a message.
        
        For real-time messages, we typically don't have full context unless
        we've fetched thread history. For historical messages, we have full context.
        
        Args:
            msg: ProcessedMessage to check
            
        Returns:
            True if we have full context, False otherwise
        """
        # Check if this is a real-time message (has extra_metadata with buffer info)
        if msg.extra_metadata and msg.extra_metadata.get("buffer_id"):
            # Real-time message - check if we have thread context
            # If it's in a thread, we might not have full context unless we fetched it
            if msg.thread_id:
                # For real-time, assume we don't have full context unless explicitly fetched
                return False
            # Main channel message - we have context
            return True
        
        # Historical messages or messages with explicit context flag
        if msg.extra_metadata and msg.extra_metadata.get("has_full_context"):
            return True
        
        # Default: assume we have context for non-real-time messages
        return True
    
    def _get_cache_key(self, channel_id: str, start_date: datetime, end_date: datetime) -> str:
        """
        Generate cache key for context fetch.
        
        Args:
            channel_id: Channel ID
            start_date: Start date
            end_date: End date
            
        Returns:
            Cache key string
        """
        # Round dates to nearest hour for cache efficiency
        start_hour = start_date.replace(minute=0, second=0, microsecond=0)
        end_hour = end_date.replace(minute=0, second=0, microsecond=0)
        return f"{channel_id}:{start_hour.isoformat()}:{end_hour.isoformat()}"
    
    def _get_cached_context(self, cache_key: str) -> Optional[List[Dict[str, Any]]]:
        """
        Get cached context if available and not expired.
        
        Args:
            cache_key: Cache key
            
        Returns:
            Cached context messages or None if not available/expired
        """
        if cache_key not in self._context_cache:
            return None
        
        cached = self._context_cache[cache_key]
        age = time.time() - cached["timestamp"]
        
        if age > self._context_cache_ttl:
            # Expired, remove from cache
            del self._context_cache[cache_key]
            return None
        
        logger.debug(f"Using cached context for {cache_key} (age: {age:.1f}s)")
        return cached["messages"]
    
    def _set_cached_context(self, cache_key: str, messages: List[Dict[str, Any]]) -> None:
        """
        Cache context messages.
        
        Args:
            cache_key: Cache key
            messages: Messages to cache
        """
        self._context_cache[cache_key] = {
            "messages": messages,
            "timestamp": time.time(),
        }
        logger.debug(f"Cached context for {cache_key} ({len(messages)} messages)")
    
    def _invalidate_context_cache(self, channel_id: str) -> None:
        """
        Invalidate all cached context for a channel.
        
        Args:
            channel_id: Channel ID
        """
        keys_to_remove = [k for k in self._context_cache.keys() if k.startswith(f"{channel_id}:")]
        for key in keys_to_remove:
            del self._context_cache[key]
        if keys_to_remove:
            logger.debug(f"Invalidated {len(keys_to_remove)} cache entries for channel {channel_id}")
    
    def _fetch_project_context(
        self,
        project_name: Optional[str],
        message_text: str,
        limit: int = 20,
    ) -> List[Dict[str, Any]]:
        """
        Fetch relevant context from project using RAG semantic search.
        
        Args:
            project_name: Project name to search within
            message_text: Current message text (for semantic similarity)
            limit: Maximum number of context signals to return
            
        Returns:
            List of context messages in Slack message format (for compatibility)
        """
        # Check if RAG is available
        if not self._embedding_service or not self._rag_service:
            logger.debug("RAG services not available, returning empty context")
            return []
        
        if not self._rag_service.enabled:
            logger.debug("RAG service disabled, returning empty context")
            return []
        
        if not project_name:
            logger.debug("No project name provided, skipping RAG context fetch")
            return []
        
        if not message_text or not message_text.strip():
            logger.debug("No message text provided, skipping RAG context fetch")
            return []
        
        try:
            # Generate embedding for the current message
            logger.debug(f"Generating embedding for context search in project '{project_name}'")
            query_embedding = self._embedding_service.generate_embedding(message_text)
            
            if not query_embedding:
                logger.warning("Failed to generate query embedding, returning empty context")
                return []
            
            # Search for similar signals in the project
            logger.info(f"🔍 Searching RAG for similar signals in project '{project_name}'")
            similar_signals = self._rag_service.search_project_context(
                project_name=project_name,
                query_embedding=query_embedding,
                limit=limit,
                min_score=0.5,  # Minimum similarity threshold
            )
            
            if not similar_signals:
                logger.debug(f"No similar signals found in project '{project_name}'")
                return []
            
            # Convert Signal format to Slack message format for compatibility
            context_messages = []
            for signal in similar_signals:
                # Format to match Slack message structure
                context_msg = {
                    "text": signal.get("text", ""),
                    "user": signal.get("sender_name", "Unknown"),
                    "ts": signal.get("timestamp", ""),
                    "channel": signal.get("channel_name", ""),
                    "type": "rag_context",
                    "similarity_score": signal.get("similarity_score", 0),
                }
                context_messages.append(context_msg)
            
            logger.info(f"✅ Retrieved {len(context_messages)} similar signals from project '{project_name}' using RAG")
            return context_messages
            
        except Exception as e:
            logger.error(f"Error fetching project context via RAG: {e}", exc_info=True)
            return []
    
    def _fetch_channel_context(
        self,
        channel_id: str,
        current_message_ts: Optional[str] = None,
        hours_back: int = 48,
    ) -> List[Dict[str, Any]]:
        """
        Fetch recent messages from a channel for context (24-48 hour rolling window).
        
        DEPRECATED: Use _fetch_project_context() for RAG-based semantic search.
        This method is kept for backward compatibility.
        
        Args:
            channel_id: Slack channel ID
            current_message_ts: Current message timestamp (to filter it out)
            hours_back: Number of hours to look back (default: 48)
            
        Returns:
            List of formatted context messages (most recent first)
        """
        try:
            # Calculate date range (rolling window from now)
            end_date = datetime.utcnow()
            start_date = end_date - timedelta(hours=hours_back)
            
            # Check cache first
            cache_key = self._get_cache_key(channel_id, start_date, end_date)
            cached = self._get_cached_context(cache_key)
            if cached is not None:
                return cached
            
            logger.info(f"Fetching context from channel {channel_id} ({hours_back}h window)")
            
            # Fetch messages using historical fetcher
            messages = self.historical_fetcher.fetch_messages_in_range(
                channel_id=channel_id,
                start_date=start_date,
                end_date=end_date,
                batch_size_days=1,
            )
            
            if not messages:
                logger.debug(f"No messages found in context window for channel {channel_id}")
                return []
            
            # Filter out bot messages and system messages
            filtered_messages = []
            for msg in messages:
                # Skip bot messages
                if msg.get("subtype") in ["bot_message", "channel_join", "channel_leave", 
                                          "channel_topic", "channel_purpose"]:
                    continue
                
                # Skip if this is the current message we're processing
                if current_message_ts and msg.get("ts") == current_message_ts:
                    continue
                
                # Skip messages without text
                text = msg.get("text", "").strip()
                if not text:
                    continue
                
                filtered_messages.append(msg)
            
            # Limit to reasonable size (last 100 messages max)
            if len(filtered_messages) > 100:
                filtered_messages = filtered_messages[-100:]
            
            # Cache the results
            self._set_cached_context(cache_key, filtered_messages)
            
            logger.info(f"Fetched {len(filtered_messages)} context messages from channel {channel_id}")
            return filtered_messages
            
        except Exception as e:
            logger.error(f"Error fetching channel context: {e}", exc_info=True)
            return []
    
    def _format_context_for_ai(
        self,
        messages: List[Dict[str, Any]],
        limit: int = 50,
    ) -> str:
        """
        Format historical messages as conversation context for AI.
        
        Supports both Slack API format and RAG context format.
        
        Args:
            messages: List of message dictionaries (Slack API or RAG format)
            limit: Maximum number of messages to include (default: 50)
            
        Returns:
            Formatted context string
        """
        if not messages:
            return ""
        
        # Take most recent messages (they're already sorted by timestamp)
        recent_messages = messages[-limit:] if len(messages) > limit else messages
        
        formatted_lines = []
        for msg in recent_messages:
            try:
                # Check if this is RAG context format
                is_rag_context = msg.get("type") == "rag_context"
                
                # Extract sender info
                if is_rag_context:
                    # RAG format: sender name is directly in the message
                    sender_name = msg.get("user", "Unknown")
                else:
                    # Slack format: need to lookup user info
                    user_id = msg.get("user", "")
                    sender_name = "Unknown"
                    
                    if user_id:
                        user_info = self.listener._get_user_info(user_id)
                        sender_name = user_info.get("name") or user_info.get("real_name") or user_id
                
                # Extract timestamp
                ts = msg.get("ts", "")
                if ts:
                    try:
                        # Handle ISO format (from RAG) or Unix timestamp (from Slack)
                        if isinstance(ts, str) and "T" in ts:
                            # ISO format
                            dt = datetime.fromisoformat(ts.replace("Z", "+00:00"))
                            timestamp_str = dt.strftime("%Y-%m-%d %H:%M")
                        else:
                            # Unix timestamp
                            dt = datetime.fromtimestamp(float(ts))
                            timestamp_str = dt.strftime("%Y-%m-%d %H:%M")
                    except (ValueError, TypeError):
                        timestamp_str = "Unknown"
                else:
                    timestamp_str = "Unknown"
                
                # Extract text
                text = msg.get("text", "").strip()
                if not text:
                    continue
                
                # Format: [timestamp] sender_name: message_text
                # Add similarity score for RAG context (helpful for AI to gauge relevance)
                if is_rag_context and msg.get("similarity_score"):
                    score = msg.get("similarity_score", 0)
                    formatted_lines.append(f"[{timestamp_str}] {sender_name} (similarity: {score:.2f}): {text}")
                else:
                    formatted_lines.append(f"[{timestamp_str}] {sender_name}: {text}")
                
            except Exception as e:
                logger.warning(f"Error formatting message for context: {e}")
                continue
        
        context_text = "\n".join(formatted_lines)
        
        # Limit total size (approximately 2000-3000 tokens equivalent)
        max_chars = 3000
        if len(context_text) > max_chars:
            # Take the most recent portion
            lines = context_text.split("\n")
            truncated = []
            char_count = 0
            for line in reversed(lines):
                if char_count + len(line) > max_chars:
                    break
                truncated.insert(0, line)
                char_count += len(line) + 1  # +1 for newline
            
            context_text = "\n".join(truncated)
            logger.debug(f"Truncated context from {len(lines)} to {len(truncated)} messages")
        
        return context_text
    
    def handle_processed_message(self, msg: ProcessedMessage):
        """
        Called when factory produces a processed message.
        
        This is where we convert ProcessedMessage to Signal and store it.
        Uses AI to determine if signal should be created.
        """
        try:
            logger.info("=" * 80)
            logger.info("📨 PROCESSING MESSAGE")
            logger.info("=" * 80)
            logger.info(f"Message ID: {msg.message_id}")
            logger.info(f"Channel: {msg.channel_name} ({msg.channel_id})")
            logger.info(f"Sender: {msg.sender_name} ({msg.sender_type})")
            logger.info(f"Text: {msg.aggregated_text[:200]}...")
            logger.info(f"Message Count: {msg.message_count}")
            logger.info(f"Source Type: {msg.source_type}")
            
            # Parse channel name to extract project and tags
            project_name, tags = parse_channel_name(msg.channel_name)
            logger.info(f"Project: {project_name or 'Unassigned'}")
            logger.info(f"Tags: {tags or []}")
            
            # Determine if this is a real-time message
            is_real_time = bool(msg.extra_metadata and msg.extra_metadata.get("buffer_id"))
            logger.info(f"Is Real-time: {is_real_time}")
            logger.info(f"Thread ID: {msg.thread_id or 'None (main channel)'}")
            
            # Check if we have full context
            has_full_context = self._has_full_context(msg)
            logger.info(f"Has Full Context: {has_full_context}")
            
            # Check if thread has replies (for client messages)
            has_thread_reply = False
            pm_has_replied = False
            
            # Get PM user ID from config (if configured)
            pm_user_id = os.getenv("PM_USER_ID")  # Could be configured via env var
            logger.info(f"PM User ID: {pm_user_id or 'Not configured'}")
            
            if msg.thread_id:
                has_thread_reply = self._check_thread_has_reply(msg.channel_id, msg.thread_id)
                logger.info(f"Thread has reply: {has_thread_reply}")
                if pm_user_id:
                    pm_has_replied = self._check_pm_has_replied(msg.channel_id, msg.thread_id, pm_user_id)
                    logger.info(f"PM has replied: {pm_has_replied}")
            elif pm_user_id:
                # For main channel messages, check if PM has replied recently
                pm_has_replied = self._check_pm_has_replied(msg.channel_id, None, pm_user_id)
                logger.info(f"PM has replied (main channel): {pm_has_replied}")
            
            # Extract links and files info from raw messages
            has_files = False
            has_links = False
            
            if msg.raw_messages:
                for raw_msg in msg.raw_messages:
                    if isinstance(raw_msg, dict):
                        # Check for Slack files
                        files = raw_msg.get("files") or raw_msg.get("raw_event", {}).get("files", [])
                        if files:
                            has_files = True
                        # Check for email attachments
                        if raw_msg.get("attachments"):
                            has_files = True
                        # Check for links in text
                        if "http" in raw_msg.get("text", "").lower():
                            has_links = True
            
            # Also check extra_metadata
            if msg.extra_metadata:
                if msg.extra_metadata.get("has_files"):
                    has_files = True
                if msg.extra_metadata.get("links"):
                    has_links = True
            
            # Check aggregated text for links
            if "http" in msg.aggregated_text.lower():
                has_links = True
            
            logger.info(f"Has Files: {has_files}")
            logger.info(f"Has Links: {has_links}")
            # Extract actual links count from the message (will be populated in signal)
            if msg.raw_messages:
                # Quick check for links in raw messages
                temp_links = []
                for raw_msg in msg.raw_messages:
                    if isinstance(raw_msg, dict):
                        text = raw_msg.get("text", "") or raw_msg.get("raw_event", {}).get("text", "")
                        if text and "http" in text.lower():
                            import re
                            url_pattern = re.compile(r'(?:https?|ftp|ftps|mailto)://[^\s<>"{}|\\^`\[\]]+', re.IGNORECASE)
                            temp_links.extend(url_pattern.findall(text))
                if temp_links:
                    logger.debug(f"Found {len(temp_links)} potential links in message text")
            logger.info("-" * 80)
            
            # Use AI to determine if we should create a signal
            logger.info("🤖 Calling AI service for initial classification...")
            decision = self.ai_service.should_create_signal(
                message_text=msg.aggregated_text,
                sender_type=msg.sender_type,
                has_thread_reply=has_thread_reply,
                channel_name=msg.channel_name,
                is_real_time=is_real_time,
                has_full_context=has_full_context,
                channel_tags=tags,
                pm_has_replied=pm_has_replied,
                has_files=has_files,
                has_links=has_links,
            )
            
            # Check if context fetch is needed and beneficial
            needs_context = decision.get("needs_context", False)
            confidence = decision.get("confidence", "medium")
            
            logger.info("=" * 80)
            logger.info("📊 INITIAL CLASSIFICATION RESULTS")
            logger.info("=" * 80)
            logger.info(f"Should Create Signal: {decision['should_create_signal']}")
            logger.info(f"Needs Context: {needs_context}")
            logger.info(f"Confidence: {confidence}")
            logger.info(f"Message Type: {decision.get('message_type', 'N/A')}")
            logger.info(f"Actionability: {decision.get('actionability', 'N/A')}")
            logger.info(f"Urgency: {decision.get('urgency', 'N/A')}")
            logger.info(f"Sentiment: {decision.get('sentiment', 'N/A')}")
            logger.info(f"Requires Reply: {decision.get('requires_reply', False)}")
            logger.info(f"Requires Task: {decision.get('requires_task', False)}")
            logger.info(f"Reason: {decision.get('reason', 'N/A')}")
            logger.info("=" * 80)
            
            # Fetch context if needed and we don't have full context
            if needs_context and not has_full_context and is_real_time:
                logger.info(
                    f"🔍 Context fetch needed for message in {msg.channel_name} "
                    f"(confidence: {confidence}, urgency: {decision.get('urgency')}, "
                    f"sender: {msg.sender_type})"
                )
                
                # Fetch context using RAG (project-wide semantic search)
                context_start_time = time.time()
                context_messages = self._fetch_project_context(
                    project_name=project_name,
                    message_text=msg.aggregated_text,
                    limit=20,  # Get top 20 most similar signals
                )
                context_fetch_duration = time.time() - context_start_time
                
                if context_messages:
                    logger.info(
                        f"✅ Fetched {len(context_messages)} context signals via RAG "
                        f"in {context_fetch_duration:.2f}s from project '{project_name}'"
                    )
                    
                    # Format context for AI
                    formatted_context = self._format_context_for_ai(context_messages, limit=50)
                    
                    if formatted_context:
                        context_size = len(formatted_context)
                        logger.info(
                            f"📚 Using {len(context_messages)} context messages "
                            f"({context_size} chars) for classification"
                        )
                        
                        # Re-classify with context
                        classification_start_time = time.time()
                        classification_with_context = self.ai_service.classify_message_with_context(
                            message_text=msg.aggregated_text,
                            context_messages=formatted_context,
                            sender_type=msg.sender_type,
                            channel_name=msg.channel_name,
                            has_files=has_files,
                            has_links=has_links,
                        )
                        classification_duration = time.time() - classification_start_time
                        
                        logger.info(
                            f"🤖 Re-classified with context in {classification_duration:.2f}s - "
                            f"urgency: {classification_with_context.get('urgency')} "
                            f"(was {decision.get('urgency')}), "
                            f"actionability: {classification_with_context.get('actionability')} "
                            f"(was {decision.get('actionability')})"
                        )
                        
                        # Update decision with context-aware classification
                        decision.update({
                            "message_type": classification_with_context.get("message_type"),
                            "actionability": classification_with_context.get("actionability"),
                            "sentiment": classification_with_context.get("sentiment"),
                            "urgency": classification_with_context.get("urgency"),
                            "requires_reply": classification_with_context.get("requires_reply"),
                            "requires_task": classification_with_context.get("requires_task"),
                            "needs_context": False,  # Context has been fetched
                            "confidence": "high",  # Higher confidence with context
                            "reason": decision.get("reason", "") + " (with context)",
                        })
                        
                        # Re-evaluate should_create_signal based on new classification
                        # Use similar logic as Rule 3 in should_create_signal
                        old_should_create = decision["should_create_signal"]
                        
                        if msg.sender_type == "internal":
                            requires_explicit_action = (
                                classification_with_context.get("requires_task", False) or
                                classification_with_context.get("actionability") in ["action", "both"]
                            )
                            is_at_least_medium_urgency = classification_with_context.get("urgency") in ["medium", "high", "critical"]
                            has_files_with_action = (has_files or has_links) and requires_explicit_action
                            decision["should_create_signal"] = (requires_explicit_action and is_at_least_medium_urgency) or has_files_with_action
                        else:
                            # External sender
                            requires_action = (
                                classification_with_context.get("requires_task", False) or
                                classification_with_context.get("requires_reply", False) or
                                classification_with_context.get("actionability") in ["action", "both"]
                            )
                            is_not_low_urgency = classification_with_context.get("urgency") != "low"
                            decision["should_create_signal"] = requires_action and is_not_low_urgency
                        
                        if old_should_create != decision["should_create_signal"]:
                            logger.info(
                                f"🔄 Context changed signal decision: "
                                f"{'CREATE' if decision['should_create_signal'] else 'SKIP'} "
                                f"(was {'CREATE' if old_should_create else 'SKIP'})"
                            )
                    else:
                        logger.warning("Context fetched but empty after formatting - proceeding without context")
                else:
                    logger.warning(f"No context signals found via RAG for project '{project_name}' - proceeding without context")
            elif needs_context and has_full_context:
                logger.debug("Context needed but already have full context - skipping fetch")
            elif needs_context and not is_real_time:
                logger.debug("Context needed but not a real-time message - skipping fetch")
            
            # Only create signal if AI says we should
            if not decision["should_create_signal"]:
                logger.info("=" * 80)
                logger.info("⏭️  SKIPPING SIGNAL CREATION")
                logger.info("=" * 80)
                logger.info(f"Reason: {decision.get('reason', 'N/A')}")
                logger.info(f"Message Type: {decision.get('message_type', 'N/A')}")
                logger.info(f"Actionability: {decision.get('actionability', 'N/A')}")
                logger.info(f"Urgency: {decision.get('urgency', 'N/A')}")
                logger.info(f"Message Preview: {msg.aggregated_text[:200]}...")
                logger.info(f"Context Info:")
                logger.info(f"  - Is Real-time: {is_real_time}")
                logger.info(f"  - Has Full Context: {has_full_context}")
                logger.info(f"  - Tags: {tags}")
                logger.info(f"  - PM Has Replied: {pm_has_replied}")
                logger.info(f"  - Thread Has Reply: {has_thread_reply}")
                logger.info(f"  - Needs Context: {needs_context}")
                logger.info(f"  - Confidence: {decision.get('confidence', 'medium')}")
                logger.info(f"  - Sender Type: {msg.sender_type}")
                logger.info(f"  - Has Files: {has_files}")
                logger.info(f"  - Has Links: {has_links}")
                logger.info("=" * 80)
                return
            
            # Create signal from processed message
            logger.info("=" * 80)
            logger.info("✅ CREATING SIGNAL")
            logger.info("=" * 80)
            logger.info("Creating Signal object from ProcessedMessage...")
            signal = Signal.from_processed_message(msg)
            
            # Set project name and tags
            signal.project_name = project_name
            signal.tags = tags
            logger.info(f"Set project: {project_name}, tags: {tags}")
            
            # Enrich signal with AI classification
            signal.message_type = decision.get("message_type")
            signal.actionability = decision.get("actionability")
            signal.sentiment = decision.get("sentiment")
            signal.needs_reply = decision.get("requires_reply", signal.needs_reply)
            logger.info(f"Enriched with classification: type={signal.message_type}, actionability={signal.actionability}, sentiment={signal.sentiment}")
            
            # Update priority based on urgency
            urgency = decision.get("urgency", "medium")
            old_priority = signal.priority
            if urgency == "critical":
                signal.priority = "urgent"
            elif urgency == "high":
                signal.priority = "high"
            elif urgency == "low":
                signal.priority = "low"
            # medium stays as is
            logger.info(f"Priority: {old_priority} -> {signal.priority} (based on urgency: {urgency})")
            
            # Extract tasks if needed
            if decision.get("requires_task"):
                tasks = self.ai_service.extract_tasks(
                    message_text=msg.aggregated_text,
                    context={
                        "sender_name": msg.sender_name,
                        "channel_name": msg.channel_name,
                        "sender_type": msg.sender_type,
                    },
                )
                if tasks:
                    signal.extracted_tasks = tasks
            
            # Generate draft reply if signal requires a response
            if signal.needs_reply or decision.get("requires_reply") or signal.actionability in ["reply", "both"]:
                logger.info("Generating draft reply for signal...")
                try:
                    draft_reply = self.ai_service.generate_draft_reply(
                        message_text=msg.aggregated_text,
                        sender_name=msg.sender_name,
                        sender_type=msg.sender_type,
                        channel_name=msg.channel_name,
                        sentiment=signal.sentiment,
                        message_type=signal.message_type,
                    )
                    if draft_reply:
                        signal.draft_reply = draft_reply
                        logger.info(f"✅ Generated draft reply ({len(draft_reply)} chars)")
                    else:
                        logger.warning("Draft reply generation returned None")
                except Exception as e:
                    logger.warning(f"Failed to generate draft reply: {e}")
            
            # Store signal (this will persist it)
            logger.info("Storing signal in signal store...")
            self.signal_store.add_signal(signal)
            logger.info(f"✅ Signal stored successfully")
            
            # PM Reminder Logic: Check if this is a PM message or reply to PM reminder
            if self.pm_config and self.pm_config.has_pms_configured():
                try:
                    # Check if sender is a PM
                    is_pm = self.pm_config.is_pm_user(msg.sender_id)
                    
                    if is_pm:
                        # PM sent this message - check if reminder needed
                        logger.info("📌 Detected PM message - checking if reminder needed...")
                        
                        if self.reminder_detection:
                            reminder_result = self.reminder_detection.should_create_reminder(
                                message_text=msg.aggregated_text,
                                sender_id=msg.sender_id,
                                channel_context={
                                    "channel_name": msg.channel_name,
                                    "thread_id": msg.thread_id,
                                    "project_name": project_name,
                                }
                            )
                            
                            if reminder_result.get("should_create_reminder"):
                                logger.info("✅ Adding reminder to existing signal")
                                
                                if self.reminder_service:
                                    # Check if there's already a reminder for this message within the window
                                    # Look for existing signal with reminder tag in same channel/thread
                                    existing_reminder = self._find_existing_reminder(
                                        channel_id=msg.channel_id,
                                        thread_id=msg.thread_id,
                                        pm_user_id=msg.sender_id
                                    )
                                    
                                    if existing_reminder:
                                        # Check if this is a follow-up from the PM themselves
                                        # If PM is sending another message, they might be following up
                                        # In this case, we should update the reminder with new context
                                        # rather than canceling (agentic loop approach)
                                        logger.info(f"📝 Found existing reminder {existing_reminder.signal_id} - updating with new context")
                                        
                                        # Update the existing signal's content with new aggregated text
                                        # This allows the reminder to reflect the latest context
                                        updated_text = f"{existing_reminder.aggregated_text}\n\n---\n\n{msg.aggregated_text}"
                                        self.signal_store.update_signal(
                                            existing_reminder.signal_id,
                                            {"aggregated_text": updated_text}
                                        )
                                        
                                        # Update reminder with new detection result
                                        updated_signal = self.reminder_service.add_reminder_to_signal(
                                            signal=existing_reminder,
                                            pm_message=msg,
                                            detection_result=reminder_result
                                        )
                                        logger.info(f"✅ Reminder updated with new context: {updated_signal.signal_id}")
                                    else:
                                        # Add reminder to the signal we just created
                                        updated_signal = self.reminder_service.add_reminder_to_signal(
                                            signal=signal,
                                            pm_message=msg,
                                            detection_result=reminder_result
                                        )
                                        logger.info(f"✅ Reminder added to signal: {updated_signal.signal_id}")
                            else:
                                logger.info(f"⏭️  No reminder needed: {reminder_result.get('reason')}")
                    
                    else:
                        # Not from PM - check if this is a reply to an active reminder
                        logger.debug("Checking if message is reply to active reminder...")
                        
                        if self.reply_detection and self.reminder_service:
                            active_reminder = self.reply_detection.find_active_reminder_for_message(msg)
                            
                            if active_reminder:
                                logger.info(f"📬 Found active reminder {active_reminder.signal_id} for this message")
                                
                                # Check if reply answers the question
                                answers_question = self.reply_detection.check_if_reply_answers(
                                    message=msg,
                                    reminder_signal=active_reminder
                                )
                                
                                if answers_question:
                                    logger.info("✅ Reply answers question - cancelling reminder")
                                    self.reminder_service.cancel_reminder(
                                        signal_id=active_reminder.signal_id,
                                        reason="replied"
                                    )
                                    
                                    # Check if follow-up needed
                                    follow_up_data = self.reply_detection.detect_follow_up_needed(
                                        reply=msg,
                                        original_reminder=active_reminder
                                    )
                                    
                                    if follow_up_data:
                                        logger.info("📝 Creating follow-up signal")
                                        follow_up_signal = self.reply_detection.create_follow_up_signal(
                                            follow_up_data=follow_up_data,
                                            original_reminder=active_reminder,
                                            reply_message=msg
                                        )
                                        logger.info(f"✅ Follow-up signal created: {follow_up_signal.signal_id}")
                                else:
                                    logger.info("⏭️  Reply doesn't fully answer - keeping reminder active")
                
                except Exception as e:
                    logger.error(f"Error in PM reminder logic: {e}", exc_info=True)
                    # Continue processing even if reminder logic fails
            
            # Log signal creation
            used_context = decision.get("reason", "").endswith("(with context)")
            logger.info("=" * 80)
            logger.info("🎯 SIGNAL GENERATED AND STORED")
            logger.info("=" * 80)
            logger.info(f"ID: {signal.signal_id}")
            logger.info(f"Source: {signal.source_type}")
            logger.info(f"Channel: {signal.channel_name}")
            logger.info(f"Project: {signal.project_name or 'Unassigned'}")
            logger.info(f"Tags: {signal.tags or []}")
            logger.info(f"Sender: {signal.sender_name} ({signal.sender_type})")
            logger.info(f"Priority: {signal.priority}")
            logger.info(f"Type: {signal.message_type}")
            logger.info(f"Actionability: {signal.actionability}")
            logger.info(f"Sentiment: {signal.sentiment}")
            logger.info(f"Needs Reply: {signal.needs_reply}")
            logger.info(f"Draft Reply: {'Yes' if signal.draft_reply else 'No'}")
            logger.info(f"Confidence: {decision.get('confidence', 'medium')}")
            if used_context:
                logger.info("📚 Classification used context from recent channel messages")
            if signal.extracted_tasks:
                logger.info(f"Tasks Extracted: {len(signal.extracted_tasks)}")
            logger.info(f"Messages: {signal.message_count}")
            logger.info(f"Has Files: {signal.is_file}")
            links_count = len(signal.links) if signal.links else 0
            logger.info(f"Links Extracted: {links_count}")
            if signal.links and links_count > 0:
                logger.debug(f"Links: {', '.join(signal.links[:5])}{'...' if links_count > 5 else ''}")
            logger.debug(f"Text: {signal.aggregated_text[:200]}...")
            logger.info("=" * 80)
        
        except Exception as e:
            logger.error("=" * 80)
            logger.error("❌ ERROR HANDLING PROCESSED MESSAGE")
            logger.error("=" * 80)
            logger.error(f"Error: {str(e)}")
            logger.error(f"Message ID: {msg.message_id if 'msg' in locals() else 'Unknown'}")
            logger.error(f"Channel: {msg.channel_name if 'msg' in locals() else 'Unknown'}")
            logger.error(f"Message Text: {msg.aggregated_text[:200] if 'msg' in locals() else 'Unknown'}...")
            logger.error("=" * 80)
            logger.error(f"Error handling processed message: {e}", exc_info=True)
    
    def start(self):
        """Start the service."""
        if self.is_running:
            logger.warning("Service already running")
            return
        
        logger.info("=" * 80)
        logger.info("🚀 Starting Message Processor Service")
        logger.info("=" * 80)
        logger.info(f"External users configured: {len(self.config['external_user_ids'])}")
        logger.info(f"External domains configured: {len(self.config['external_domains'])}")
        
        # Test AI service connection
        logger.info("🤖 Testing AI service connection...")
        if self.ai_service.test_connection():
            logger.info("✅ AI service connected successfully")
        else:
            logger.warning("AI service connection failed - signals will be created with basic rules only")
        
        logger.info("=" * 80)
        
        # Start Slack factory
        logger.info("Starting Slack message factory...")
        self.factory.start()
        
        # Start email components if available
        if self.email_factory and self.email_poller:
            try:
                logger.info("Starting email processing...")
                self.email_factory.start()
                self.email_poller.start()
                logger.info("✅ Email processing started")
            except Exception as e:
                logger.error(f"Error starting email processing: {e}", exc_info=True)
        
        # Start listener (this will block)
        logger.info("Starting Slack listener...")
        self.is_running = True
        self.listener.start()
    
    def stop(self):
        """Stop the service."""
        if not self.is_running:
            logger.debug("Service not running, nothing to stop")
            return
        
        logger.info("=" * 80)
        logger.info("🛑 Stopping Message Processor Service")
        logger.info("=" * 80)
        
        # Stop Slack factory
        logger.info("Stopping Slack message factory...")
        self.factory.stop()
        
        # Stop email components if available
        if self.email_poller:
            logger.info("Stopping email poller...")
            self.email_poller.stop()
        
        if self.email_factory:
            logger.info("Stopping email factory...")
            self.email_factory.stop()
        
        # Stop listener
        if self.listener.socket_client:
            logger.info("Closing Slack socket client...")
            self.listener.socket_client.close()
        
        self.is_running = False
        logger.info("✅ Service stopped successfully")
    
    def get_stats(self):
        """Get service statistics."""
        return {
            "service": {
                "is_running": self.is_running,
                "config": {
                    "external_user_count": len(self.config["external_user_ids"]),
                    "external_domain_count": len(self.config["external_domains"]),
                },
            },
            "factory": self.factory.get_stats(),
            "signals": self.signal_store.get_stats(),
        }
    
    def get_signals(
        self,
        limit: Optional[int] = None,
        sender_type: Optional[str] = None,
        priority: Optional[str] = None,
        project_name: Optional[str] = None,
        tags: Optional[List[str]] = None,
        status: Optional[str] = None,
    ):
        """Get signals from store with optional filtering."""
        return self.signal_store.get_signals(
            limit=limit,
            sender_type=sender_type,
            priority=priority,
            project_name=project_name,
            tags=tags,
            status=status,
        )
    
    def process_historical_messages(
        self,
        channel_identifier: str,
        start_date: datetime,
        end_date: datetime,
        batch_size_days: int = 1,
    ) -> Dict[str, Any]:
        """
        Process historical messages from a channel within a date range.
        
        Fetches all messages, groups them by conversation/thread, summarizes,
        and creates signals directly (no debounce).
        
        Args:
            channel_identifier: Channel name (e.g., "#general") or channel ID
            start_date: Start date (inclusive)
            end_date: End date (inclusive)
            batch_size_days: Fetch messages in batches of N days (default: 1)
            
        Returns:
            Dictionary with processing statistics
        """
        logger.info(f"Starting historical message processing: channel={channel_identifier}, "
                   f"start={start_date.date()}, end={end_date.date()}")
        
        # Get channel ID
        channel_id = self.historical_fetcher._get_channel_id(channel_identifier)
        if not channel_id:
            raise ValueError(f"Channel not found: {channel_identifier}")
        
        # Get channel info
        try:
            response = self.listener.web_client.conversations_info(channel=channel_id)
            if not response["ok"]:
                raise ValueError(f"Failed to get channel info: {response.get('error')}")
            channel_info = {
                "id": response["channel"]["id"],
                "name": response["channel"]["name"],
                "is_private": response["channel"].get("is_private", False),
            }
            channel_name = channel_info["name"]
        except Exception as e:
            logger.error(f"Error getting channel info: {e}", exc_info=True)
            raise
        
        stats = {
            "messages_fetched": 0,
            "conversations_grouped": 0,
            "signals_created": 0,
            "signals_skipped": 0,
            "errors": 0,
        }
        
        # Fetch all messages
        logger.info("Fetching all messages from channel...")
        all_messages = self.historical_fetcher.fetch_messages_in_range(
            channel_id=channel_id,
            start_date=start_date,
            end_date=end_date,
            batch_callback=None,  # No batch callback, we'll process all at once
            batch_size_days=batch_size_days,
        )
        
        stats["messages_fetched"] = len(all_messages)
        logger.info(f"Fetched {len(all_messages)} messages")
        
        if not all_messages:
            logger.info("No messages found in date range")
            return stats
        
        # Group messages by conversation/thread
        logger.info("Grouping messages by conversation/thread...")
        conversations = self._group_messages_by_conversation(all_messages, channel_info)
        stats["conversations_grouped"] = len(conversations)
        logger.info(f"Grouped into {len(conversations)} conversations")
        
        # Process each conversation
        for i, conversation in enumerate(conversations, 1):
            try:
                logger.debug(f"Processing conversation {i}/{len(conversations)}: {len(conversation['messages'])} messages")
                
                # Create signal from conversation
                signal_created = self._create_signal_from_conversation(
                    conversation=conversation,
                    channel_info=channel_info,
                    channel_name=channel_name,
                )
                
                if signal_created:
                    stats["signals_created"] += 1
                else:
                    stats["signals_skipped"] += 1
                    
            except Exception as e:
                stats["errors"] += 1
                logger.error(f"Error processing conversation: {e}", exc_info=True)
        
        logger.info(f"Historical processing complete: {stats}")
        return stats
    
    def _group_messages_by_conversation(
        self,
        messages: List[Dict[str, Any]],
        channel_info: Dict[str, Any],
    ) -> List[Dict[str, Any]]:
        """
        Group messages by conversation/thread.
        
        Args:
            messages: List of raw Slack messages
            channel_info: Channel information
            
        Returns:
            List of conversation groups, each containing:
            - thread_id: Thread timestamp (or None for main channel)
            - messages: List of messages in this conversation
            - sender_id: Primary sender ID
            - sender_name: Primary sender name
            - sender_type: internal/external
            - first_ts: First message timestamp
            - last_ts: Last message timestamp
        """
        from collections import defaultdict
        
        # Group by thread_ts (or ts if no thread)
        conversation_groups = defaultdict(list)
        
        for msg in messages:
            # Skip bot messages and system messages
            if msg.get("bot_id") or msg.get("subtype") in ["bot_message", "channel_join", "channel_leave"]:
                continue
            
            # Determine conversation key
            thread_ts = msg.get("thread_ts")
            if thread_ts:
                # This is a thread reply
                conversation_key = thread_ts
            else:
                # Main channel message (use its own ts as key)
                conversation_key = msg.get("ts")
            
            conversation_groups[conversation_key].append(msg)
        
        # Convert to list of conversation dicts
        conversations = []
        for conversation_key, msgs in conversation_groups.items():
            # Sort messages by timestamp
            msgs.sort(key=lambda m: float(m.get("ts", 0)))
            
            # Get primary sender (first message sender)
            first_msg = msgs[0]
            sender_id = first_msg.get("user", "")
            
            # Get sender info
            sender_name = "unknown"
            sender_email = ""
            sender_type = "internal"
            
            if sender_id:
                user_info = self.listener._get_user_info(sender_id)
                sender_name = user_info.get("name") or user_info.get("real_name") or "unknown"
                sender_email = user_info.get("email", "")
                sender_type = self.factory._determine_sender_type(sender_id, sender_email)
            
            conversations.append({
                "thread_id": conversation_key if conversation_key != msgs[0].get("ts") else None,
                "messages": msgs,
                "sender_id": sender_id,
                "sender_name": sender_name,
                "sender_type": sender_type,
                "first_ts": msgs[0].get("ts"),
                "last_ts": msgs[-1].get("ts"),
            })
        
        return conversations
    
    def _create_signal_from_conversation(
        self,
        conversation: Dict[str, Any],
        channel_info: Dict[str, Any],
        channel_name: str,
    ) -> bool:
        """
        Create a signal from a grouped conversation.
        
        Args:
            conversation: Conversation dict with messages and metadata
            channel_info: Channel information
            channel_name: Channel name
            
        Returns:
            True if signal was created, False if skipped
        """
        import uuid
        from datetime import datetime
        
        # Aggregate message texts
        message_texts = []
        for msg in conversation["messages"]:
            text = msg.get("text", "").strip()
            if text:
                message_texts.append(text)
        
        if not message_texts:
            logger.debug("Skipping conversation with no text")
            return False
        
        aggregated_text = "\n".join(message_texts)
        
        # Parse channel name to extract project and tags
        project_name, tags = parse_channel_name(channel_name)
        
        # Historical messages have full context
        is_real_time = False
        has_full_context = True
        
        # Check if thread has replies (for client messages)
        has_thread_reply = False
        pm_has_replied = False
        
        # Get PM user ID from config (if configured)
        pm_user_id = os.getenv("PM_USER_ID")
        
        if conversation["thread_id"]:
            has_thread_reply = self._check_thread_has_reply(
                channel_info["id"],
                conversation["thread_id"]
            )
            if pm_user_id:
                pm_has_replied = self._check_pm_has_replied(
                    channel_info["id"],
                    conversation["thread_id"],
                    pm_user_id
                )
        elif pm_user_id:
            pm_has_replied = self._check_pm_has_replied(
                channel_info["id"],
                None,
                pm_user_id
            )
        
        # Use AI to determine if we should create a signal
        decision = self.ai_service.should_create_signal(
            message_text=aggregated_text,
            sender_type=conversation["sender_type"],
            has_thread_reply=has_thread_reply,
            channel_name=channel_name,
            is_real_time=is_real_time,
            has_full_context=has_full_context,
            channel_tags=tags,
            pm_has_replied=pm_has_replied,
        )
        
        # Only create signal if AI says we should
        if not decision["should_create_signal"]:
            logger.debug(f"Skipping signal creation: {decision['reason']}")
            return False
        
        # Create signal directly (bypass factory)
        signal_id = str(uuid.uuid4())
        
        # Determine priority based on sender type
        if conversation["sender_type"] == "external":
            priority = "high"
            needs_reply = True
        else:
            priority = "medium"
            needs_reply = False
        
        # Update priority based on AI urgency
        urgency = decision.get("urgency", "medium")
        if urgency == "critical":
            priority = "urgent"
        elif urgency == "high":
            priority = "high"
        elif urgency == "low":
            priority = "low"
        
        # Create signal
        signal = Signal(
            signal_id=signal_id,
            source_type="slack",
            aggregated_text=aggregated_text,
            message_count=len(conversation["messages"]),
            channel_id=channel_info["id"],
            channel_name=channel_name,
            sender_id=conversation["sender_id"],
            sender_name=conversation["sender_name"],
            sender_type=conversation["sender_type"],
            first_message_timestamp=datetime.fromtimestamp(float(conversation["first_ts"])).isoformat(),
            last_message_timestamp=datetime.fromtimestamp(float(conversation["last_ts"])).isoformat(),
            created_at=datetime.utcnow().isoformat(),
            priority=priority,
            needs_reply=decision.get("requires_reply", needs_reply),
            message_type=decision.get("message_type"),
            actionability=decision.get("actionability"),
            sentiment=decision.get("sentiment"),
            thread_id=conversation["thread_id"],
            project_name=project_name,
            tags=tags,
            extra_metadata={
                "historical": True,
                "conversation_size": len(conversation["messages"]),
            },
        )
        
        # Extract tasks if needed
        if decision.get("requires_task"):
            tasks = self.ai_service.extract_tasks(
                message_text=aggregated_text,
                context={
                    "sender_name": conversation["sender_name"],
                    "channel_name": channel_name,
                    "sender_type": conversation["sender_type"],
                },
            )
            if tasks:
                signal.extracted_tasks = tasks
        
        # Generate draft reply if signal requires a response
        if signal.needs_reply or decision.get("requires_reply") or signal.actionability in ["reply", "both"]:
            logger.debug("Generating draft reply for historical signal...")
            try:
                draft_reply = self.ai_service.generate_draft_reply(
                    message_text=aggregated_text,
                    sender_name=conversation["sender_name"],
                    sender_type=conversation["sender_type"],
                    channel_name=channel_name,
                    sentiment=signal.sentiment,
                    message_type=signal.message_type,
                )
                if draft_reply:
                    signal.draft_reply = draft_reply
                    logger.debug(f"Generated draft reply for historical signal ({len(draft_reply)} chars)")
            except Exception as e:
                logger.warning(f"Failed to generate draft reply for historical signal: {e}")
        
        # Store signal
        self.signal_store.add_signal(signal)
        
        logger.info(f"Created signal {signal_id} from conversation: {conversation['sender_name']} "
                   f"({conversation['sender_type']}), {len(conversation['messages'])} messages, "
                   f"priority={priority}, draft_reply={'Yes' if signal.draft_reply else 'No'}")
        
        return True
