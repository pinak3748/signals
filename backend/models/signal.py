"""
Signal Model

Represents a processed communication signal from any channel.
Signals are the core entity in the system - they represent aggregated,
processed messages ready for classification and action.
"""

import json
import os
from datetime import datetime
from typing import Optional, List, Dict, Any
from dataclasses import dataclass, asdict
from pathlib import Path
from threading import Lock

from factories.base_factory import ProcessedMessage
from utils.logger import get_logger

logger = get_logger("models.signal")


@dataclass
class Signal:
    """
    A processed communication signal.
    
    Signals are created from ProcessedMessages and represent
    actionable communication that needs attention or classification.
    """
    
    # Identification
    signal_id: str  # Unique identifier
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
    created_at: str  # When signal was created
    
    # Prioritization
    priority: str  # "urgent", "high", "medium", "low"
    needs_reply: bool  # True if external sender requires response
    
    # Classification (filled by AI later)
    message_type: Optional[str] = None  # "request", "question", "update", etc.
    actionability: Optional[str] = None  # "action", "reply", "both", "none"
    extracted_tasks: Optional[List[Dict[str, Any]]] = None
    sentiment: Optional[str] = None  # "positive", "neutral", "negative", "frustrated"
    
    # Context
    thread_id: Optional[str] = None
    project_name: Optional[str] = None  # Extracted from channel name (e.g., "geoside")
    tags: Optional[List[str]] = None  # Channel tags (e.g., ["general"], ["ext", "mobile"])
    
    # Additional metadata
    extra_metadata: Optional[Dict[str, Any]] = None
    slack_message_link: Optional[str] = None  # Link to open message in Slack
    email_message_link: Optional[str] = None  # Link to open email in Gmail
    links: Optional[List[str]] = None  # Array of links/URLs found in the message
    is_file: bool = False  # True if message contains file attachments
    
    # Draft reply (AI-generated for messages requiring response)
    draft_reply: Optional[str] = None  # AI-generated draft reply
    
    @classmethod
    def from_processed_message(cls, msg: ProcessedMessage) -> "Signal":
        """
        Create a Signal from a ProcessedMessage.
        
        Args:
            msg: ProcessedMessage from factory
            
        Returns:
            Signal object with initial prioritization
        """
        # Determine priority based on sender type
        if msg.sender_type == "external":
            priority = "high"  # Client messages are high priority
            needs_reply = True
        else:
            priority = "medium"  # Internal messages are medium priority
            needs_reply = False
        
        # Generate message links based on source type
        slack_link = None
        email_link = None
        
        if msg.source_type == "slack":
            slack_link = cls._generate_slack_message_link(
                channel_id=msg.channel_id,
                timestamp=msg.first_message_timestamp,
                thread_id=msg.thread_id,
            )
        elif msg.source_type == "email":
            # Extract message_id from extra_metadata or raw_messages
            message_id = None
            if msg.extra_metadata:
                message_ids = msg.extra_metadata.get("message_ids")
                if message_ids and len(message_ids) > 0:
                    message_id = message_ids[0]  # Use first message ID for link
            
            # Fallback to checking raw_messages
            if not message_id and msg.raw_messages:
                if len(msg.raw_messages) > 0:
                    message_id = msg.raw_messages[0].get("message_id")
            
            # Fallback to using message_id itself if it looks like a Gmail ID
            if not message_id and msg.message_id and len(msg.message_id) > 10:
                message_id = msg.message_id
            
            if message_id:
                email_link = cls._generate_gmail_message_link(message_id)
        
        # Extract links and files from raw messages
        links, has_file = cls._extract_links_and_files(msg)
        
        return cls(
            signal_id=msg.message_id,
            source_type=msg.source_type,
            aggregated_text=msg.aggregated_text,
            message_count=msg.message_count,
            channel_id=msg.channel_id,
            channel_name=msg.channel_name,
            sender_id=msg.sender_id,
            sender_name=msg.sender_name,
            sender_type=msg.sender_type,
            first_message_timestamp=msg.first_message_timestamp,
            last_message_timestamp=msg.last_message_timestamp,
            created_at=datetime.utcnow().isoformat(),
            priority=priority,
            needs_reply=needs_reply,
            thread_id=msg.thread_id,
            project_name=None,  # Will be set by message processor from channel name
            tags=None,  # Will be set by message processor from channel name
            extra_metadata=msg.extra_metadata,
            slack_message_link=slack_link,
            email_message_link=email_link,
            links=links if links else None,
            is_file=has_file,
        )
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert signal to dictionary."""
        return asdict(self)
    
    def to_json(self) -> str:
        """Convert signal to JSON string."""
        try:
            signal_dict = self.to_dict()
            # Ensure all fields are JSON-serializable
            json_str = json.dumps(signal_dict, ensure_ascii=False, default=str)
            return json_str
        except Exception as e:
            logger.error(f"Error serializing signal {self.signal_id} to JSON: {e}")
            logger.error(f"Signal dict: {self.to_dict()}")
            raise
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Signal":
        """
        Create Signal from dictionary.
        
        Handles legacy fields and missing optional fields.
        """
        # Handle legacy field: project_id -> project_name
        if "project_id" in data and "project_name" not in data:
            data["project_name"] = data.pop("project_id")
        
        # Ensure all required fields are present
        # Remove any fields that don't exist in the Signal dataclass
        signal_fields = {
            'signal_id', 'source_type', 'aggregated_text', 'message_count',
            'channel_id', 'channel_name', 'sender_id', 'sender_name', 'sender_type',
            'first_message_timestamp', 'last_message_timestamp', 'created_at',
            'priority', 'needs_reply', 'message_type', 'actionability',
            'extracted_tasks', 'sentiment', 'thread_id', 'project_name',
            'tags', 'extra_metadata', 'slack_message_link', 'email_message_link',
            'links', 'is_file', 'draft_reply'
        }
        
        # Filter to only include valid fields
        filtered_data = {k: v for k, v in data.items() if k in signal_fields}
        
        return cls(**filtered_data)
    
    def get_title(self) -> str:
        """
        Generate a better title for the signal.
        
        If there are multiple extracted tasks, creates a summary title.
        Otherwise, returns a truncated version of the aggregated text.
        
        Returns:
            Title string for display
        """
        # If we have multiple tasks, create a summary title
        if self.extracted_tasks and len(self.extracted_tasks) > 1:
            task_count = len(self.extracted_tasks)
            # Get the first few task titles
            task_titles = [task.get("title", "") for task in self.extracted_tasks[:3]]
            if task_count <= 3:
                # If 3 or fewer tasks, list them
                return f"{task_count} tasks: {', '.join(task_titles)}"
            else:
                # If more than 3, show first few and count
                return f"{task_count} tasks: {', '.join(task_titles)}..."
        elif self.extracted_tasks and len(self.extracted_tasks) == 1:
            # Single task - use its title
            task_title = self.extracted_tasks[0].get("title", "")
            if task_title:
                return task_title
        
        # Fallback: truncate aggregated text
        max_length = 100
        if len(self.aggregated_text) <= max_length:
            return self.aggregated_text
        return self.aggregated_text[:max_length] + "..."
    
    @staticmethod
    def _generate_slack_message_link(
        channel_id: str,
        timestamp: str,
        thread_id: Optional[str] = None,
        workspace_domain: Optional[str] = None
    ) -> Optional[str]:
        """
        Generate a Slack message link.
        
        Args:
            channel_id: Slack channel ID
            timestamp: Slack timestamp (e.g., "1765532970.479059")
            thread_id: Optional thread timestamp
            workspace_domain: Optional workspace domain (e.g., "myworkspace")
            
        Returns:
            Slack message URL or None if not a Slack message
        """
        if not channel_id or not timestamp:
            return None
        
        # Convert timestamp to Slack format (remove decimal point)
        # Format: p{timestamp_without_decimal}
        ts_part = timestamp.split(".")[0] if "." in timestamp else timestamp
        
        # Get workspace domain from environment or use placeholder
        if not workspace_domain:
            import os
            workspace_domain = os.getenv("SLACK_WORKSPACE_DOMAIN", "app.slack.com")
        
        # Construct the base URL
        base_url = f"https://{workspace_domain}/archives/{channel_id}/p{ts_part}"
        
        # Add thread parameter if this is a thread message
        if thread_id:
            thread_ts = thread_id.split(".")[0] if "." in thread_id else thread_id
            base_url += f"?thread_ts={thread_ts}"
        
        return base_url
    
    @staticmethod
    def _generate_gmail_message_link(message_id: str) -> Optional[str]:
        """
        Generate a Gmail message link.
        
        Args:
            message_id: Gmail message ID
            
        Returns:
            Gmail message URL or None if not valid
        """
        if not message_id:
            return None
        
        # Gmail web URL format: https://mail.google.com/mail/u/0/#inbox/{message_id}
        return f"https://mail.google.com/mail/u/0/#inbox/{message_id}"
    
    @staticmethod
    def _normalize_url(url: str) -> str:
        """
        Normalize URL for deduplication.
        
        Args:
            url: URL string to normalize
            
        Returns:
            Normalized URL string
        """
        if not url:
            return url
        
        url = url.strip()
        
        # Remove trailing slash (except for root URLs)
        if url.endswith('/') and len(url) > 1:
            url = url[:-1]
        
        # Lowercase the domain part (but preserve path case)
        try:
            from urllib.parse import urlparse, urlunparse
            parsed = urlparse(url)
            # Lowercase scheme and netloc (domain)
            normalized = urlunparse((
                parsed.scheme.lower(),
                parsed.netloc.lower(),
                parsed.path,
                parsed.params,
                parsed.query,
                parsed.fragment
            ))
            return normalized
        except Exception:
            # If parsing fails, just return lowercase version
            return url.lower()
    
    @staticmethod
    def _extract_links_from_slack_blocks(blocks: List[Dict]) -> List[str]:
        """
        Extract links from Slack message blocks.
        
        Args:
            blocks: List of Slack block dictionaries
            
        Returns:
            List of extracted URLs
        """
        links = []
        if not blocks:
            return links
        
        for block in blocks:
            if not isinstance(block, dict):
                continue
            
            block_type = block.get("type", "")
            
            # Extract from block elements
            elements = block.get("elements", [])
            for element in elements:
                if not isinstance(element, dict):
                    continue
                
                # Check for URL in element
                element_url = element.get("url")
                if element_url:
                    links.append(element_url)
                
                # Check for link in text elements
                if element.get("type") == "link":
                    link_url = element.get("url")
                    if link_url:
                        links.append(link_url)
                
                # Recursively check nested elements
                nested_elements = element.get("elements", [])
                if nested_elements:
                    links.extend(Signal._extract_links_from_slack_blocks([{"elements": nested_elements}]))
            
            # Check for URL in block itself
            block_url = block.get("url")
            if block_url:
                links.append(block_url)
            
            # Check for image URL
            image_url = block.get("image_url")
            if image_url:
                links.append(image_url)
        
        return links
    
    @staticmethod
    def _extract_links_from_slack_attachments(attachments: List[Dict]) -> List[str]:
        """
        Extract links from Slack attachments (link unfurling).
        
        Args:
            attachments: List of Slack attachment dictionaries
            
        Returns:
            List of extracted URLs
        """
        links = []
        if not attachments:
            return links
        
        for attachment in attachments:
            if not isinstance(attachment, dict):
                continue
            
            # Extract title link
            title_link = attachment.get("title_link")
            if title_link:
                links.append(title_link)
            
            # Extract image URLs
            image_url = attachment.get("image_url")
            if image_url:
                links.append(image_url)
            
            thumb_url = attachment.get("thumb_url")
            if thumb_url:
                links.append(thumb_url)
            
            # Extract from attachment fields
            fields = attachment.get("fields", [])
            for field in fields:
                if isinstance(field, dict):
                    # Check field value for URLs
                    value = field.get("value", "")
                    if value and isinstance(value, str):
                        # Use regex to find URLs in field value
                        import re
                        url_pattern = re.compile(
                            r'(?:https?|ftp|ftps|mailto)://[^\s<>"{}|\\^`\[\]]+',
                            re.IGNORECASE
                        )
                        found_urls = url_pattern.findall(value)
                        links.extend(found_urls)
            
            # Extract from attachment actions
            actions = attachment.get("actions", [])
            for action in actions:
                if isinstance(action, dict):
                    action_url = action.get("url")
                    if action_url:
                        links.append(action_url)
            
            # Extract from attachment footer
            footer = attachment.get("footer")
            if isinstance(footer, str):
                import re
                url_pattern = re.compile(
                    r'(?:https?|ftp|ftps|mailto)://[^\s<>"{}|\\^`\[\]]+',
                    re.IGNORECASE
                )
                found_urls = url_pattern.findall(footer)
                links.extend(found_urls)
        
        return links
    
    @staticmethod
    def _extract_links_from_email_html(html_content: str) -> List[str]:
        """
        Extract links from email HTML content.
        
        Args:
            html_content: HTML content string
            
        Returns:
            List of extracted URLs
        """
        links = []
        if not html_content:
            return links
        
        try:
            import re
            from html.parser import HTMLParser
            
            # Extract href attributes from <a> tags
            href_pattern = re.compile(
                r'<a[^>]+href=["\']([^"\']+)["\']',
                re.IGNORECASE
            )
            href_links = href_pattern.findall(html_content)
            links.extend(href_links)
            
            # Extract src attributes from <img> tags (if they're URLs)
            src_pattern = re.compile(
                r'<img[^>]+src=["\']((?:https?|ftp|ftps)://[^"\']+)["\']',
                re.IGNORECASE
            )
            src_links = src_pattern.findall(html_content)
            links.extend(src_links)
            
            # Also extract any plain URLs in the HTML
            url_pattern = re.compile(
                r'(?:https?|ftp|ftps|mailto)://[^\s<>"{}|\\^`\[\]]+',
                re.IGNORECASE
            )
            plain_urls = url_pattern.findall(html_content)
            links.extend(plain_urls)
            
        except Exception as e:
            logger.warning(f"Error extracting links from email HTML: {e}")
        
        return links
    
    @staticmethod
    def _extract_links_and_files(msg: ProcessedMessage) -> tuple[List[str], bool]:
        """
        Extract links and detect files from raw messages.
        
        Comprehensively extracts links from:
        - Aggregated text (using improved regex)
        - Slack message blocks
        - Slack attachments (link unfurling)
        - Slack files
        - Email HTML content
        - Email attachments
        - Extra metadata
        
        Args:
            msg: ProcessedMessage to extract from
            
        Returns:
            Tuple of (list of normalized, deduplicated links, has_file boolean)
        """
        import re
        
        links_set = set()  # Use set for automatic deduplication
        has_file = False
        
        # Improved URL regex pattern - catches more formats
        # Supports: http://, https://, ftp://, ftps://, mailto:
        # Also handles Slack-formatted links: <http://...|text>
        url_pattern = re.compile(
            r'(?:https?|ftp|ftps|mailto)://[^\s<>"{}|\\^`\[\]]+|'
            r'<(?:https?|ftp|ftps|mailto)://[^>|]+(?:\|[^>]+)?>',
            re.IGNORECASE
        )
        
        # Extract links from aggregated text
        text_links = url_pattern.findall(msg.aggregated_text)
        for link in text_links:
            # Clean Slack-formatted links: <http://...|text> -> http://...
            if link.startswith('<') and '|' in link:
                link = link[1:].split('|')[0]
            elif link.startswith('<') and link.endswith('>'):
                link = link[1:-1]
            normalized = Signal._normalize_url(link)
            if normalized:
                links_set.add(normalized)
        
        # Check raw messages for files and additional links
        if msg.raw_messages:
            for raw_msg in msg.raw_messages:
                if not isinstance(raw_msg, dict):
                    continue
                
                # Extract from raw message text
                raw_text = raw_msg.get("text", "")
                if raw_text:
                    raw_text_links = url_pattern.findall(raw_text)
                    for link in raw_text_links:
                        if link.startswith('<') and '|' in link:
                            link = link[1:].split('|')[0]
                        elif link.startswith('<') and link.endswith('>'):
                            link = link[1:-1]
                        normalized = Signal._normalize_url(link)
                        if normalized:
                            links_set.add(normalized)
                
                # Extract from raw_event if present
                raw_event = raw_msg.get("raw_event", {})
                if isinstance(raw_event, dict):
                    # Extract from raw_event text
                    event_text = raw_event.get("text", "")
                    if event_text:
                        event_text_links = url_pattern.findall(event_text)
                        for link in event_text_links:
                            if link.startswith('<') and '|' in link:
                                link = link[1:].split('|')[0]
                            elif link.startswith('<') and link.endswith('>'):
                                link = link[1:-1]
                            normalized = Signal._normalize_url(link)
                            if normalized:
                                links_set.add(normalized)
                    
                    # Extract from Slack blocks
                    blocks = raw_event.get("blocks", [])
                    if blocks:
                        block_links = Signal._extract_links_from_slack_blocks(blocks)
                        for link in block_links:
                            normalized = Signal._normalize_url(link)
                            if normalized:
                                links_set.add(normalized)
                    
                    # Extract from Slack attachments (link unfurling)
                    slack_attachments = raw_event.get("attachments", [])
                    if slack_attachments:
                        attachment_links = Signal._extract_links_from_slack_attachments(slack_attachments)
                        for link in attachment_links:
                            normalized = Signal._normalize_url(link)
                            if normalized:
                                links_set.add(normalized)
                    
                    # Slack files
                    files = raw_event.get("files", [])
                    if files:
                        has_file = True
                        for file_info in files:
                            if isinstance(file_info, dict):
                                permalink = file_info.get("permalink") or file_info.get("url_private")
                                if permalink:
                                    normalized = Signal._normalize_url(permalink)
                                    if normalized:
                                        links_set.add(normalized)
                
                # Also check top-level files field
                files = raw_msg.get("files", [])
                if files:
                    has_file = True
                    for file_info in files:
                        if isinstance(file_info, dict):
                            permalink = file_info.get("permalink") or file_info.get("url_private")
                            if permalink:
                                normalized = Signal._normalize_url(permalink)
                                if normalized:
                                    links_set.add(normalized)
                
                # Extract from Slack blocks at top level
                blocks = raw_msg.get("blocks", [])
                if blocks:
                    block_links = Signal._extract_links_from_slack_blocks(blocks)
                    for link in block_links:
                        normalized = Signal._normalize_url(link)
                        if normalized:
                            links_set.add(normalized)
                
                # Extract from Slack attachments at top level
                slack_attachments = raw_msg.get("attachments", [])
                if slack_attachments:
                    attachment_links = Signal._extract_links_from_slack_attachments(slack_attachments)
                    for link in attachment_links:
                        normalized = Signal._normalize_url(link)
                        if normalized:
                            links_set.add(normalized)
                
                # Email attachments
                email_attachments = raw_msg.get("attachments", [])
                if email_attachments:
                    has_file = True
                    for att in email_attachments:
                        if isinstance(att, dict):
                            att_url = att.get("url") or att.get("attachment_url")
                            if att_url:
                                normalized = Signal._normalize_url(att_url)
                                if normalized:
                                    links_set.add(normalized)
                
                # Extract from email HTML content
                html_content = raw_msg.get("html") or raw_msg.get("html_content")
                if html_content:
                    html_links = Signal._extract_links_from_email_html(html_content)
                    for link in html_links:
                        normalized = Signal._normalize_url(link)
                        if normalized:
                            links_set.add(normalized)
                
                # Extract from email body if it contains HTML
                body = raw_msg.get("body", "")
                if body and ("<a" in body.lower() or "<img" in body.lower() or "href=" in body.lower()):
                    html_links = Signal._extract_links_from_email_html(body)
                    for link in html_links:
                        normalized = Signal._normalize_url(link)
                        if normalized:
                            links_set.add(normalized)
        
        # Also check extra_metadata for files/links
        if msg.extra_metadata:
            if msg.extra_metadata.get("has_files"):
                has_file = True
            metadata_links = msg.extra_metadata.get("links", [])
            if metadata_links:
                for link in metadata_links:
                    if isinstance(link, str):
                        normalized = Signal._normalize_url(link)
                        if normalized:
                            links_set.add(normalized)
        
        # Convert set to sorted list for consistent output
        links_list = sorted(list(links_set))
        return (links_list, has_file)
    

class SignalStore:
    """
    Signal store with PostgreSQL as primary storage.
    
    Provides thread-safe storage and retrieval of signals using PostgreSQL.
    Falls back to in-memory storage if database is unavailable.
    """
    
    def __init__(
        self,
        max_signals: int = 10000,
        storage_path: Optional[Path] = None,
        use_database: bool = True,
    ):
        """
        Initialize the signal store.
        
        Args:
            max_signals: Maximum number of signals to keep in memory cache
            storage_path: Optional path to signals.jsonl file for backup
            use_database: Whether to use PostgreSQL (default: True)
        """
        self.max_signals = max_signals
        self._lock = Lock()
        self._use_database = use_database
        self._db_available = False
        self._repository = None
        
        # In-memory cache for fast reads
        self._cache: List[Signal] = []
        self._cache_loaded = False
        
        # Set storage path for JSONL backup
        if storage_path:
            self.storage_path = Path(storage_path)
        else:
            current_dir = Path.cwd()
            if (current_dir / "signals.jsonl").exists():
                self.storage_path = current_dir / "signals.jsonl"
            elif (current_dir / "backend" / "signals.jsonl").exists():
                self.storage_path = current_dir / "backend" / "signals.jsonl"
            else:
                backend_dir = Path(__file__).parent.parent if Path(__file__).parent.name == "models" else Path(__file__).parent
                self.storage_path = backend_dir / "signals.jsonl"
        
        logger.info("=" * 80)
        logger.info("📁 SIGNAL STORE INITIALIZATION")
        logger.info("=" * 80)
        logger.info(f"Database enabled: {use_database}")
        logger.info(f"Backup storage path: {self.storage_path.absolute()}")
        
        # Log process info for debugging Celery workers
        import os
        logger.info(f"Process ID: {os.getpid()}")
        logger.info(f"Process name: {os.getenv('CELERY_WORKER_NAME', 'unknown')}")
        
        # Initialize RAG services for context-aware indexing
        self._embedding_service = None
        self._rag_service = None
        self._init_rag_services()
        
        # Initialize database connection
        if use_database:
            self._init_database()
        else:
            logger.info("Database disabled, using in-memory storage only")
            self._load_from_jsonl()
        
        # Log final state
        logger.info(f"Final state - Database available: {self._db_available}")
        logger.info(f"Final state - Repository initialized: {self._repository is not None}")
        logger.info("=" * 80)
    
    def _init_rag_services(self) -> None:
        """Initialize RAG and embedding services for context indexing."""
        try:
            from services.embedding_service import EmbeddingService
            from services.rag_service import RAGService
            
            logger.info("🔌 Initializing RAG services...")
            
            # Initialize embedding service
            self._embedding_service = EmbeddingService()
            
            # Initialize RAG service
            self._rag_service = RAGService()
            
            # Test connections
            if self._rag_service.enabled:
                rag_connected = self._rag_service.test_connection()
                embedding_connected = self._embedding_service.test_connection()
                
                if rag_connected and embedding_connected:
                    logger.info("✅ RAG services initialized successfully")
                else:
                    logger.warning("⚠️  RAG services partially initialized (some tests failed)")
            else:
                logger.info("RAG service is disabled via configuration")
                
        except ImportError as e:
            logger.warning(f"⚠️  RAG services not available: {e}")
            logger.warning("Signals will be stored without RAG indexing")
            self._embedding_service = None
            self._rag_service = None
        except Exception as e:
            logger.error(f"❌ Failed to initialize RAG services: {e}", exc_info=True)
            logger.warning("Continuing without RAG indexing")
            self._embedding_service = None
            self._rag_service = None
    
    def _init_database(self) -> None:
        """Initialize database connection and schema."""
        try:
            # Ensure backend directory is in Python path for imports
            import sys
            import os
            from pathlib import Path
            
            # Get the backend directory (parent of models directory)
            backend_dir = Path(__file__).parent.parent
            backend_dir_str = str(backend_dir)
            
            # Add to path if not already there
            if backend_dir_str not in sys.path:
                sys.path.insert(0, backend_dir_str)
                logger.debug(f"Added {backend_dir_str} to Python path")
            
            # Now import db module
            from db import (
                get_db_connection,
                initialize_database,
                check_database_health,
                SignalRepository,
            )
            
            logger.info("🔌 Initializing PostgreSQL connection...")
            
            # Log database configuration for debugging
            from config.database import get_database_config
            db_config = get_database_config()
            logger.info(f"Database config - Host: {db_config.host}:{db_config.port}")
            logger.info(f"Database config - Database: {db_config.database}")
            logger.info(f"Database config - User: {db_config.user}")
            
            # Get database connection
            db = get_db_connection()
            logger.info(f"Database connection object retrieved: {type(db)}")
            
            # Try to connect
            logger.info("Attempting to establish database connection...")
            if not db.connect():
                logger.error("❌ Failed to connect to database - connect() returned False")
                logger.error("This might be due to:")
                logger.error("  1. Database server not running")
                logger.error("  2. Incorrect database credentials")
                logger.error("  3. Network connectivity issues")
                logger.error("  4. Environment variables not set in Celery worker")
                self._db_available = False
                self._load_from_jsonl()
                return
            
            logger.info("✅ Database connection established")
            
            # Initialize schema
            logger.info("Initializing database schema...")
            if initialize_database(db):
                self._db_available = True
                self._repository = SignalRepository(db)
                
                # Check health
                health = check_database_health(db)
                logger.info(f"✅ Database initialized successfully")
                logger.info(f"   Signals in database: {health.get('signals_count', 0)}")
                logger.info(f"   Schema version: {health.get('schema_version', 'N/A')}")
                logger.info(f"   Database available: {self._db_available}")
                logger.info(f"   Repository initialized: {self._repository is not None}")
            else:
                logger.warning("⚠️  Database initialization failed (initialize_database returned False), falling back to JSONL")
                self._db_available = False
                self._load_from_jsonl()
                
        except ImportError as e:
            import sys
            import os
            logger.error(f"⚠️  Database module not available: {e}", exc_info=True)
            logger.error(f"Python path: {sys.path}")
            logger.error(f"Current working directory: {os.getcwd()}")
            logger.error(f"Backend directory: {backend_dir_str if 'backend_dir_str' in locals() else 'unknown'}")
            logger.error(f"File location: {__file__}")
            logger.warning("Falling back to JSONL storage")
            self._db_available = False
            self._load_from_jsonl()
            
        except Exception as e:
            logger.error(f"❌ Failed to initialize database: {e}", exc_info=True)
            logger.warning("Falling back to JSONL storage")
            self._db_available = False
            self._load_from_jsonl()
    
    def add_signal(self, signal: Signal) -> None:
        """
        Add a signal to the store.
        
        Args:
            signal: Signal to add
        """
        with self._lock:
            logger.info(f"📦 Adding signal {signal.signal_id} to store...")
            logger.debug(f"   Signal details: channel={signal.channel_name}, sender={signal.sender_name}, "
                        f"priority={signal.priority}, type={signal.message_type}")
            
            # Validate signal can be serialized
            try:
                signal_dict = signal.to_dict()
                logger.debug(f"   Signal serialization test: OK")
            except Exception as e:
                logger.error(f"   ❌ Signal serialization failed: {e}")
                logger.error(f"   Signal data: {signal.to_dict()}")
                raise
            
            # Primary: Save to database
            if self._db_available and self._repository:
                try:
                    result = self._repository.create(signal_dict)
                    if result:
                        logger.info(f"✅ Saved signal {signal.signal_id} to PostgreSQL")
                    else:
                        logger.warning(f"⚠️  Database save returned None for {signal.signal_id}")
                        # Fall back to JSONL
                        self._persist_to_jsonl(signal)
                except Exception as e:
                    logger.error(f"❌ Database save failed for {signal.signal_id}: {e}")
                    # Fall back to JSONL
                    self._persist_to_jsonl(signal)
            else:
                # Database not available, use JSONL
                self._persist_to_jsonl(signal)
            
            # Update in-memory cache
            self._cache.append(signal)
            if len(self._cache) > self.max_signals:
                self._cache.pop(0)
            
            # Index in Qdrant for RAG (non-blocking - failures won't prevent signal storage)
            self._index_in_qdrant(signal, signal_dict)
            
            logger.info(f"✅ Signal {signal.signal_id} stored (cache size: {len(self._cache)})")
    
    def _index_in_qdrant(self, signal: Signal, signal_dict: Dict[str, Any]) -> None:
        """
        Index signal in Qdrant for semantic search (non-blocking).
        
        Args:
            signal: Signal object to index
            signal_dict: Signal dictionary representation
        """
        if not self._embedding_service or not self._rag_service:
            logger.debug("RAG services not available, skipping Qdrant indexing")
            return
        
        if not self._rag_service.enabled:
            logger.debug("RAG service disabled, skipping Qdrant indexing")
            return
        
        # Skip indexing if no project name (can't search without project context)
        if not signal.project_name:
            logger.debug(f"Signal {signal.signal_id} has no project name, skipping RAG indexing")
            return
        
        try:
            # Generate embedding for the signal text
            logger.debug(f"Generating embedding for signal {signal.signal_id}")
            embedding = self._embedding_service.generate_embedding(signal.aggregated_text)
            
            if not embedding:
                logger.warning(f"Failed to generate embedding for signal {signal.signal_id}, skipping RAG indexing")
                return
            
            # Index in Qdrant
            success = self._rag_service.index_signal(
                signal_id=signal.signal_id,
                embedding=embedding,
                signal_data=signal_dict,
            )
            
            if success:
                logger.debug(f"✅ Indexed signal {signal.signal_id} in Qdrant")
            else:
                logger.warning(f"Failed to index signal {signal.signal_id} in Qdrant")
                
        except Exception as e:
            # Log but don't fail - RAG indexing is optional
            logger.error(f"Error indexing signal {signal.signal_id} in Qdrant: {e}", exc_info=True)
    
    def get_signals(
        self,
        limit: Optional[int] = None,
        sender_type: Optional[str] = None,
        priority: Optional[str] = None,
        needs_reply: Optional[bool] = None,
        project_name: Optional[str] = None,
        tags: Optional[List[str]] = None,
        status: Optional[str] = None,
    ) -> List[Signal]:
        """
        Get signals with optional filtering.
        
        Args:
            limit: Maximum number of signals to return
            sender_type: Filter by sender type ("internal" or "external")
            priority: Filter by priority level
            needs_reply: Filter by needs_reply flag
            project_name: Filter by project name (e.g., "geoside")
            tags: Filter by tags - signal must have at least one of these tags
            status: Filter by status ("active", "done", "ignored")
            
        Returns:
            List of signals matching criteria (newest first)
        """
        logger.debug(f"Getting signals from signal store (db_available={self._db_available}, repository={self._repository is not None})")
        
        # If database was supposed to be available but isn't, try to re-initialize
        if self._use_database and not self._db_available:
            logger.warning("Database not available but should be - attempting to re-initialize...")
            try:
                self._init_database()
            except Exception as e:
                logger.error(f"Failed to re-initialize database: {e}")
        
        # Try database first
        if self._db_available and self._repository:
            logger.debug("Getting signals from database")
            try:
                results = self._repository.get_all(
                    limit=limit,
                    sender_type=sender_type,
                    priority=priority,
                    needs_reply=needs_reply,
                    project_name=project_name,
                    tags=tags,
                    status=status,
                )
                
                # Convert to Signal objects
                logger.debug(f"Retrieved {len(results) if results else 0} signals from database")
                signals = []
                for row in results:
                    try:
                        signals.append(Signal.from_dict(row))
                    except Exception as e:
                        logger.warning(f"Failed to parse signal from DB: {e}")
                        continue
                
                logger.debug(f"Successfully parsed {len(signals)} signals from database")
                return signals
                
            except Exception as e:
                logger.error(f"❌ Database query failed: {e}", exc_info=True)
                # Fall through to cache
        else:
            logger.debug(f"Skipping database query - db_available={self._db_available}, repository={self._repository is not None}")
        
        # Fallback: Use in-memory cache
        with self._lock:
            filtered = self._cache.copy()
            
            if sender_type:
                filtered = [s for s in filtered if s.sender_type == sender_type]
            
            if priority:
                filtered = [s for s in filtered if s.priority == priority]
            
            if needs_reply is not None:
                filtered = [s for s in filtered if s.needs_reply == needs_reply]
            
            if project_name:
                filtered = [s for s in filtered if s.project_name == project_name]
            
            if tags:
                filtered = [
                    s for s in filtered 
                    if s.tags and any(tag in s.tags for tag in tags)
                ]
            
            # Sort by created_at (newest first)
            filtered.sort(key=lambda s: s.created_at, reverse=True)
            
            if limit:
                filtered = filtered[:limit]
            
            return filtered
    
    def get_signal_by_id(self, signal_id: str) -> Optional[Signal]:
        """
        Get a specific signal by ID.
        
        Args:
            signal_id: Signal ID to find
            
        Returns:
            Signal if found, None otherwise
        """
        # Try database first
        if self._db_available and self._repository:
            try:
                result = self._repository.get_by_id(signal_id)
                if result:
                    return Signal.from_dict(result)
            except Exception as e:
                logger.error(f"❌ Database query failed for signal {signal_id}: {e}")
        
        # Fallback: Check cache
        with self._lock:
            for signal in self._cache:
                if signal.signal_id == signal_id:
                    return signal
            return None
    
    def update_signal(self, signal_id: str, updates: Dict[str, Any]) -> bool:
        """
        Update a signal's fields.
        
        Args:
            signal_id: Signal ID to update
            updates: Dictionary of fields to update
            
        Returns:
            True if updated, False if not found
        """
        # Try database first
        if self._db_available and self._repository:
            try:
                result = self._repository.update(signal_id, updates)
                if result:
                    # Update cache
                    with self._lock:
                        for i, signal in enumerate(self._cache):
                            if signal.signal_id == signal_id:
                                signal_dict = signal.to_dict()
                                signal_dict.update(updates)
                                self._cache[i] = Signal.from_dict(signal_dict)
                                break
                    return True
            except Exception as e:
                logger.error(f"❌ Database update failed for signal {signal_id}: {e}")
        
        # Fallback: Update cache only
        with self._lock:
            for i, signal in enumerate(self._cache):
                if signal.signal_id == signal_id:
                    signal_dict = signal.to_dict()
                    signal_dict.update(updates)
                    self._cache[i] = Signal.from_dict(signal_dict)
                    return True
            return False
    
    def update_status(self, signal_id: str, status: str) -> bool:
        """
        Update a signal's status.
        
        Args:
            signal_id: Signal ID to update
            status: New status ("active", "done", "ignored", "draft")
            
        Returns:
            True if updated, False otherwise
        """
        valid_statuses = ["active", "done", "ignored", "to_do"]
        if status not in valid_statuses:
            logger.warning(f"Invalid status '{status}', must be one of {valid_statuses}")
            return False
        
        return self.update_signal(signal_id, {"status": status})
    
    def get_stats(self) -> Dict[str, Any]:
        """
        Get statistics about the signal store.
        
        Returns:
            Dictionary with store statistics
        """
        # Try database first
        if self._db_available and self._repository:
            try:
                stats = self._repository.get_stats()
                stats["storage_type"] = "postgresql"
                stats["cache_size"] = len(self._cache)
                return stats
            except Exception as e:
                logger.error(f"❌ Database stats query failed: {e}")
        
        # Fallback: Calculate from cache
        with self._lock:
            total = len(self._cache)
            external = len([s for s in self._cache if s.sender_type == "external"])
            internal = len([s for s in self._cache if s.sender_type == "internal"])
            needs_reply_count = len([s for s in self._cache if s.needs_reply])
            
            priority_counts = {}
            for signal in self._cache:
                priority_counts[signal.priority] = priority_counts.get(signal.priority, 0) + 1
            
            return {
                "total_signals": total,
                "active_signals": total,  # All in cache are considered active
                "external_signals": external,
                "internal_signals": internal,
                "signals_needing_reply": needs_reply_count,
                "priority_breakdown": priority_counts,
                "storage_type": "in-memory",
                "cache_size": total,
                "max_capacity": self.max_signals,
                "usage_percent": round((total / self.max_signals) * 100, 2),
            }
    
    def clear(self) -> None:
        """Clear all signals from store (cache only, not database)."""
        with self._lock:
            self._cache.clear()
            logger.info("✅ Cleared in-memory cache")
    
    def is_database_available(self) -> bool:
        """
        Check if database is available.
        
        Returns:
            True if PostgreSQL is connected and working
        """
        return self._db_available and self._repository is not None
    
    def get_database_health(self) -> Dict[str, Any]:
        """
        Get database health information.
        
        Returns:
            Dictionary with database health status
        """
        if not self._use_database:
            return {"status": "disabled", "message": "Database is disabled"}
        
        if not self._db_available:
            return {"status": "unavailable", "message": "Database connection failed"}
        
        try:
            from db import check_database_health, get_db_connection
            return check_database_health(get_db_connection())
        except Exception as e:
            return {"status": "error", "message": str(e)}
    
    def _persist_to_jsonl(self, signal: Signal) -> None:
        """
        Persist signal to JSONL file (backup storage).
        
        Args:
            signal: Signal to persist
        """
        try:
            self.storage_path.parent.mkdir(parents=True, exist_ok=True)
            json_str = signal.to_json()
            
            with open(self.storage_path, "a", encoding="utf-8") as f:
                f.write(json_str + "\n")
                f.flush()
                os.fsync(f.fileno())
            
            logger.debug(f"💾 Persisted signal {signal.signal_id} to JSONL backup")
            
        except Exception as e:
            logger.error(f"❌ Failed to persist signal {signal.signal_id} to JSONL: {e}")
    
    def _load_from_jsonl(self) -> None:
        """Load signals from JSONL backup storage."""
        if not self.storage_path.exists():
            logger.info(f"JSONL storage file does not exist: {self.storage_path.absolute()}")
            return
        
        try:
            loaded_count = 0
            error_count = 0
            
            with open(self.storage_path, "r", encoding="utf-8") as f:
                for line_num, line in enumerate(f, 1):
                    if not line.strip():
                        continue
                    try:
                        signal_dict = json.loads(line)
                        signal = Signal.from_dict(signal_dict)
                        
                        if signal.source_type == "slack" and not signal.slack_message_link:
                            signal.slack_message_link = Signal._generate_slack_message_link(
                                channel_id=signal.channel_id,
                                timestamp=signal.first_message_timestamp,
                                thread_id=signal.thread_id,
                            )
                        
                        self._cache.append(signal)
                        loaded_count += 1
                    except Exception as e:
                        error_count += 1
                        logger.warning(f"Error loading signal from line {line_num}: {e}")
            
            if len(self._cache) > self.max_signals:
                self._cache = self._cache[-self.max_signals:]
            
            self._cache_loaded = True
            logger.info(f"✅ Loaded {loaded_count} signals from JSONL ({error_count} errors)")
            
        except Exception as e:
            logger.error(f"❌ Failed to load signals from JSONL: {e}", exc_info=True)
    
    def migrate_jsonl_to_database(self) -> Dict[str, Any]:
        """
        Migrate signals from JSONL file to database.
        
        Returns:
            Migration statistics
        """
        if not self._db_available or not self._repository:
            return {"status": "error", "message": "Database not available"}
        
        if not self.storage_path.exists():
            return {"status": "skipped", "message": "No JSONL file to migrate"}
        
        logger.info("🔄 Starting JSONL to PostgreSQL migration...")
        
        migrated = 0
        errors = 0
        skipped = 0
        
        try:
            with open(self.storage_path, "r", encoding="utf-8") as f:
                for line_num, line in enumerate(f, 1):
                    if not line.strip():
                        continue
                    
                    try:
                        signal_dict = json.loads(line)
                        signal_id = signal_dict.get("signal_id")
                        
                        # Check if already exists
                        if self._repository.exists(signal_id):
                            skipped += 1
                            continue
                        
                        # Add status field if missing
                        if "status" not in signal_dict:
                            signal_dict["status"] = "active"
                        
                        # Create in database
                        if self._repository.create(signal_dict):
                            migrated += 1
                        else:
                            errors += 1
                            
                    except Exception as e:
                        errors += 1
                        logger.warning(f"Migration error at line {line_num}: {e}")
            
            logger.info(f"✅ Migration complete: {migrated} migrated, {skipped} skipped, {errors} errors")
            
            return {
                "status": "completed",
                "migrated": migrated,
                "skipped": skipped,
                "errors": errors,
            }
            
        except Exception as e:
            logger.error(f"❌ Migration failed: {e}", exc_info=True)
            return {"status": "error", "message": str(e)}
