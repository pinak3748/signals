"""
Email Poller Service

Polls Gmail API every 5 minutes to fetch new emails and process them.
"""

import time
import threading
from typing import List, Optional, Dict, Any
from datetime import datetime, timedelta

from services.gmail_client import GmailClient
from models.email_tracker import EmailTracker
from factories.email_factory import EmailMessageFactory
from utils.logger import get_logger

logger = get_logger("email_poller")


class EmailPoller:
    """
    Background service that polls Gmail for new emails.
    
    Features:
    - Polls every 5 minutes (configurable)
    - Uses historyId for incremental sync
    - Falls back to query-based fetch if historyId is too old
    - Filters by monitored email addresses
    - Processes emails through EmailMessageFactory
    """
    
    def __init__(
        self,
        gmail_client: GmailClient,
        email_factory: EmailMessageFactory,
        email_tracker: EmailTracker,
        monitored_addresses: List[str],
        poll_interval_minutes: int = 5,
        historical_days: int = 7,
    ):
        """
        Initialize email poller.
        
        Args:
            gmail_client: Authenticated GmailClient instance
            email_factory: EmailMessageFactory for processing emails
            email_tracker: EmailTracker for duplicate detection
            monitored_addresses: List of email addresses to monitor
            poll_interval_minutes: Minutes between polls (default: 5)
            historical_days: Days of history to fetch on first run (default: 7)
        """
        self.gmail_client = gmail_client
        self.email_factory = email_factory
        self.email_tracker = email_tracker
        self.monitored_addresses = monitored_addresses
        self.poll_interval_seconds = poll_interval_minutes * 60
        self.historical_days = historical_days
        
        self.is_running = False
        self._poll_thread: Optional[threading.Thread] = None
        self._stop_event = threading.Event()
        
        # Statistics
        self.stats = {
            "polls_completed": 0,
            "emails_fetched": 0,
            "emails_processed": 0,
            "emails_skipped": 0,
            "last_poll_time": None,
            "next_poll_time": None,
            "errors": 0,
        }
    
    def start(self) -> None:
        """Start the polling service."""
        if self.is_running:
            logger.warning("Email poller already running")
            return
        
        self.is_running = True
        self._stop_event.clear()
        
        # Start polling thread
        self._poll_thread = threading.Thread(target=self._poll_loop, daemon=True)
        self._poll_thread.start()
        
        logger.info(f"Email poller started (interval: {self.poll_interval_seconds}s)")
        
        # Do initial sync immediately
        threading.Thread(target=self._initial_sync, daemon=True).start()
    
    def stop(self) -> None:
        """Stop the polling service."""
        if not self.is_running:
            return
        
        logger.info("Stopping email poller...")
        self.is_running = False
        self._stop_event.set()
        
        if self._poll_thread and self._poll_thread.is_alive():
            self._poll_thread.join(timeout=10)
        
        logger.info("Email poller stopped")
    
    def _initial_sync(self) -> None:
        """Perform initial sync of historical emails."""
        logger.info(f"Starting initial email sync (last {self.historical_days} days)...")
        
        try:
            # Calculate date range
            end_date = datetime.now()
            start_date = end_date - timedelta(days=self.historical_days)
            
            # Build query
            query = self.gmail_client.build_query(
                from_addresses=self.monitored_addresses,
                after_date=start_date,
            )
            
            logger.info(f"Fetching emails with query: {query}")
            
            # Fetch all messages
            all_messages = []
            page_token = None
            
            while True:
                result = self.gmail_client.list_messages(
                    query=query,
                    max_results=500,
                    page_token=page_token,
                )
                
                messages = result.get('messages', [])
                if not messages:
                    break
                
                all_messages.extend(messages)
                logger.info(f"Fetched {len(all_messages)} emails so far...")
                
                page_token = result.get('nextPageToken')
                if not page_token:
                    break
            
            logger.info(f"Total emails fetched: {len(all_messages)}")
            
            # Process each email
            processed_count = 0
            skipped_count = 0
            
            for msg_ref in all_messages:
                message_id = msg_ref['id']
                
                # Check if already processed
                if self.email_tracker.is_processed(message_id):
                    skipped_count += 1
                    continue
                
                # Fetch full message
                message = self.gmail_client.get_message(message_id)
                if not message:
                    continue
                
                # Parse email
                parsed_email = self.gmail_client.parse_email(message)
                
                # Filter by monitored addresses
                sender_email = parsed_email.get('sender_email', '').lower()
                if not any(addr.lower() in sender_email for addr in self.monitored_addresses):
                    skipped_count += 1
                    continue
                
                # Process through factory
                self.email_factory.ingest_message(parsed_email)
                
                # Mark as processed
                self.email_tracker.mark_processed(
                    message_id=message_id,
                    thread_id=parsed_email.get('thread_id'),
                    history_id=parsed_email.get('history_id'),
                    email_address=sender_email,
                )
                
                processed_count += 1
            
            self.stats["emails_fetched"] += len(all_messages)
            self.stats["emails_processed"] += processed_count
            self.stats["emails_skipped"] += skipped_count
            
            logger.info(f"Initial sync complete: {processed_count} processed, {skipped_count} skipped")
            
            # Get and store latest historyId from profile
            try:
                profile = self.gmail_client.get_profile()
                history_id = profile.get('historyId')
                if history_id:
                    self.email_tracker.set_latest_history_id(history_id)
                    logger.info(f"Stored latest history ID: {history_id}")
            except Exception as e:
                logger.warning(f"Could not get history ID: {e}")
        
        except Exception as e:
            self.stats["errors"] += 1
            logger.error(f"Error in initial sync: {e}", exc_info=True)
    
    def _poll_loop(self) -> None:
        """Main polling loop."""
        while self.is_running and not self._stop_event.is_set():
            try:
                self._poll_once()
                
                # Wait for next poll (or until stop event)
                self._stop_event.wait(timeout=self.poll_interval_seconds)
            
            except Exception as e:
                self.stats["errors"] += 1
                logger.error(f"Error in poll loop: {e}", exc_info=True)
                # Wait a bit before retrying
                self._stop_event.wait(timeout=60)
    
    def _poll_once(self) -> None:
        """Perform a single poll for new emails."""
        logger.info("Starting email poll...")
        self.stats["last_poll_time"] = datetime.utcnow().isoformat()
        
        try:
            # Get last history ID
            last_history_id = self.email_tracker.get_latest_history_id()
            
            if last_history_id:
                # Use incremental sync via history API
                logger.info(f"Using incremental sync (historyId: {last_history_id})")
                self._poll_via_history(last_history_id)
            else:
                # Fallback to query-based fetch
                logger.info("No history ID, using query-based fetch")
                self._poll_via_query()
            
            self.stats["polls_completed"] += 1
            next_poll = datetime.utcnow() + timedelta(seconds=self.poll_interval_seconds)
            self.stats["next_poll_time"] = next_poll.isoformat()
            
            logger.info(f"Poll complete. Next poll at {next_poll.strftime('%H:%M:%S')}")
        
        except Exception as e:
            self.stats["errors"] += 1
            logger.error(f"Error in poll: {e}", exc_info=True)
    
    def _poll_via_history(self, start_history_id: str) -> None:
        """Poll using Gmail History API."""
        try:
            history = self.gmail_client.get_history(start_history_id)
            
            if not history:
                # History ID too old, fall back to query
                logger.warning("History ID too old, falling back to query")
                self._poll_via_query()
                return
            
            history_records = history.get('history', [])
            if not history_records:
                logger.debug("No new emails since last poll")
                return
            
            logger.info(f"Found {len(history_records)} history records")
            
            processed_count = 0
            skipped_count = 0
            
            # Process each history record
            for record in history_records:
                messages_added = record.get('messagesAdded', [])
                
                for msg_added in messages_added:
                    message = msg_added.get('message', {})
                    message_id = message.get('id')
                    
                    if not message_id:
                        continue
                    
                    # Check if already processed
                    if self.email_tracker.is_processed(message_id):
                        skipped_count += 1
                        continue
                    
                    # Fetch full message
                    full_message = self.gmail_client.get_message(message_id)
                    if not full_message:
                        continue
                    
                    # Parse email
                    parsed_email = self.gmail_client.parse_email(full_message)
                    
                    # Filter by monitored addresses
                    sender_email = parsed_email.get('sender_email', '').lower()
                    if not any(addr.lower() in sender_email for addr in self.monitored_addresses):
                        skipped_count += 1
                        continue
                    
                    # Process through factory
                    self.email_factory.ingest_message(parsed_email)
                    
                    # Mark as processed
                    self.email_tracker.mark_processed(
                        message_id=message_id,
                        thread_id=parsed_email.get('thread_id'),
                        history_id=parsed_email.get('history_id'),
                        email_address=sender_email,
                    )
                    
                    processed_count += 1
            
            # Update history ID
            new_history_id = history.get('historyId')
            if new_history_id:
                self.email_tracker.set_latest_history_id(new_history_id)
            
            self.stats["emails_fetched"] += processed_count + skipped_count
            self.stats["emails_processed"] += processed_count
            self.stats["emails_skipped"] += skipped_count
            
            logger.info(f"Poll complete: {processed_count} processed, {skipped_count} skipped")
        
        except Exception as e:
            logger.error(f"Error polling via history: {e}", exc_info=True)
            raise
    
    def _poll_via_query(self) -> None:
        """Poll using query-based fetch (fallback method)."""
        try:
            # Fetch emails from last 24 hours (to avoid missing anything)
            after_date = datetime.now() - timedelta(days=1)
            
            query = self.gmail_client.build_query(
                from_addresses=self.monitored_addresses,
                after_date=after_date,
            )
            
            logger.info(f"Query-based fetch: {query}")
            
            # Fetch messages
            all_messages = []
            page_token = None
            
            while True:
                result = self.gmail_client.list_messages(
                    query=query,
                    max_results=100,  # Smaller batches for polling
                    page_token=page_token,
                )
                
                messages = result.get('messages', [])
                if not messages:
                    break
                
                all_messages.extend(messages)
                
                page_token = result.get('nextPageToken')
                if not page_token:
                    break
            
            logger.info(f"Fetched {len(all_messages)} emails")
            
            processed_count = 0
            skipped_count = 0
            
            # Process each email
            for msg_ref in all_messages:
                message_id = msg_ref['id']
                
                # Check if already processed
                if self.email_tracker.is_processed(message_id):
                    skipped_count += 1
                    continue
                
                # Fetch full message
                message = self.gmail_client.get_message(message_id)
                if not message:
                    continue
                
                # Parse email
                parsed_email = self.gmail_client.parse_email(message)
                
                # Filter by monitored addresses
                sender_email = parsed_email.get('sender_email', '').lower()
                if not any(addr.lower() in sender_email for addr in self.monitored_addresses):
                    skipped_count += 1
                    continue
                
                # Process through factory
                self.email_factory.ingest_message(parsed_email)
                
                # Mark as processed
                self.email_tracker.mark_processed(
                    message_id=message_id,
                    thread_id=parsed_email.get('thread_id'),
                    history_id=parsed_email.get('history_id'),
                    email_address=sender_email,
                )
                
                processed_count += 1
            
            # Update history ID from profile
            try:
                profile = self.gmail_client.get_profile()
                history_id = profile.get('historyId')
                if history_id:
                    self.email_tracker.set_latest_history_id(history_id)
            except Exception as e:
                logger.warning(f"Could not update history ID: {e}")
            
            self.stats["emails_fetched"] += len(all_messages)
            self.stats["emails_processed"] += processed_count
            self.stats["emails_skipped"] += skipped_count
            
            logger.info(f"Query poll complete: {processed_count} processed, {skipped_count} skipped")
        
        except Exception as e:
            logger.error(f"Error polling via query: {e}", exc_info=True)
            raise
    
    def get_stats(self) -> Dict[str, Any]:
        """Get polling statistics."""
        return {
            "poller": "EmailPoller",
            "is_running": self.is_running,
            "config": {
                "poll_interval_seconds": self.poll_interval_seconds,
                "historical_days": self.historical_days,
                "monitored_addresses": self.monitored_addresses,
            },
            "stats": self.stats,
            "tracker_stats": self.email_tracker.get_stats(),
        }
