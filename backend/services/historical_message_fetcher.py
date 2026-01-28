"""
Historical Message Fetcher Service

Fetches historical messages from Slack channels within a date range
and processes them through the message factory pipeline.
"""

import os
from datetime import datetime, timedelta
from typing import Dict, Any, Optional, List, Callable
from slack_sdk import WebClient
from slack_sdk.errors import SlackApiError

from utils.logger import get_logger

logger = get_logger("historical_fetcher")


class HistoricalMessageFetcher:
    """
    Fetches historical messages from Slack channels.
    
    Handles:
    - Fetching messages within date range
    - Fetching thread replies
    - Processing in batches to handle large volumes
    - Rate limit handling
    """
    
    def __init__(self, bot_token: Optional[str] = None):
        """
        Initialize the historical message fetcher.
        
        Args:
            bot_token: Slack Bot Token (xoxb-...). Defaults to SLACK_BOT_TOKEN env var.
        """
        self.bot_token = bot_token or os.getenv("SLACK_BOT_TOKEN")
        if not self.bot_token:
            raise ValueError("SLACK_BOT_TOKEN is required")
        
        self.web_client = WebClient(token=self.bot_token)
        
        # Rate limiting: Slack allows 1 request per second for conversations.history
        self._last_request_time = None
        self._min_request_interval = 1.0  # seconds
    
    def _rate_limit(self):
        """Ensure we don't exceed Slack rate limits."""
        import time
        if self._last_request_time:
            elapsed = time.time() - self._last_request_time
            if elapsed < self._min_request_interval:
                sleep_time = self._min_request_interval - elapsed
                time.sleep(sleep_time)
        self._last_request_time = time.time()
    
    def _get_channel_id(self, channel_identifier: str) -> Optional[str]:
        """
        Get channel ID from channel name or ID.
        
        Args:
            channel_identifier: Channel name (e.g., "#general") or channel ID
            
        Returns:
            Channel ID or None if not found
        """
        try:
            # If it's already a channel ID (starts with C)
            if channel_identifier.startswith("C"):
                return channel_identifier
            
            # Try to find by name
            # Remove # if present
            channel_name = channel_identifier.lstrip("#")
            
            # List all channels
            cursor = None
            while True:
                self._rate_limit()
                response = self.web_client.conversations_list(
                    cursor=cursor,
                    types="public_channel,private_channel",
                    limit=200
                )
                
                if not response["ok"]:
                    logger.error(f"Failed to list channels: {response.get('error')}")
                    return None
                
                for channel in response["channels"]:
                    if channel["name"] == channel_name:
                        logger.info(f"Found channel: {channel_name} -> {channel['id']}")
                        return channel["id"]
                
                cursor = response.get("response_metadata", {}).get("next_cursor")
                if not cursor:
                    break
            
            logger.warning(f"Channel not found: {channel_identifier}")
            return None
            
        except SlackApiError as e:
            logger.error(f"Error getting channel ID: {e}", exc_info=True)
            return None
    
    def _timestamp_to_slack_ts(self, dt: datetime) -> str:
        """Convert datetime to Slack timestamp string."""
        return str(dt.timestamp())
    
    def _slack_ts_to_datetime(self, ts: str) -> datetime:
        """Convert Slack timestamp to datetime."""
        return datetime.fromtimestamp(float(ts))
    
    def fetch_messages_in_range(
        self,
        channel_id: str,
        start_date: datetime,
        end_date: datetime,
        batch_callback: Optional[Callable[[List[Dict[str, Any]]], None]] = None,
        batch_size_days: int = 1,
    ) -> List[Dict[str, Any]]:
        """
        Fetch all messages in a channel within a date range.
        
        Args:
            channel_id: Slack channel ID
            start_date: Start date (inclusive)
            end_date: End date (inclusive)
            batch_callback: Optional callback to process messages in batches (deprecated, kept for compatibility)
            batch_size_days: Fetch messages in batches of N days for API rate limiting (default: 1)
            
        Returns:
            List of all messages fetched
        """
        all_messages = []
        
        logger.info(f"Fetching messages from {start_date.date()} to {end_date.date()} in channel {channel_id}")
        
        # Process in daily batches to handle large date ranges and rate limiting
        current_start = start_date
        batch_num = 0
        
        while current_start < end_date:
            batch_num += 1
            # Calculate batch end (don't exceed end_date)
            batch_end = min(current_start + timedelta(days=batch_size_days), end_date)
            
            logger.info(f"Fetching batch {batch_num}: {current_start.date()} to {batch_end.date()}")
            
            batch_messages = self._fetch_messages_batch(
                channel_id=channel_id,
                start_date=current_start,
                end_date=batch_end,
            )
            
            if batch_messages:
                logger.info(f"Fetched {len(batch_messages)} messages in batch {batch_num}")
                all_messages.extend(batch_messages)
                
                # Process batch if callback provided (for backward compatibility)
                if batch_callback:
                    try:
                        batch_callback(batch_messages)
                    except Exception as e:
                        logger.error(f"Error in batch callback: {e}", exc_info=True)
            
            # Move to next batch
            current_start = batch_end
        
        logger.info(f"Total messages fetched: {len(all_messages)}")
        return all_messages
    
    def _fetch_messages_batch(
        self,
        channel_id: str,
        start_date: datetime,
        end_date: datetime,
    ) -> List[Dict[str, Any]]:
        """
        Fetch messages in a single batch (date range).
        
        Args:
            channel_id: Slack channel ID
            start_date: Start date
            end_date: End date
            
        Returns:
            List of messages
        """
        messages = []
        cursor = None
        start_ts = self._timestamp_to_slack_ts(start_date)
        end_ts = self._timestamp_to_slack_ts(end_date)
        
        page = 0
        while True:
            page += 1
            try:
                self._rate_limit()
                response = self.web_client.conversations_history(
                    channel=channel_id,
                    oldest=start_ts,
                    latest=end_ts,
                    cursor=cursor,
                    limit=200,  # Max per request
                )
                
                if not response["ok"]:
                    error = response.get("error")
                    logger.error(f"Error fetching messages: {error}")
                    break
                
                batch = response.get("messages", [])
                if not batch:
                    break
                
                logger.debug(f"Fetched page {page}: {len(batch)} messages")
                messages.extend(batch)
                
                # Check for more pages
                cursor = response.get("response_metadata", {}).get("next_cursor")
                if not cursor:
                    break
                    
            except SlackApiError as e:
                logger.error(f"Slack API error fetching messages: {e}", exc_info=True)
                break
            except Exception as e:
                logger.error(f"Unexpected error fetching messages: {e}", exc_info=True)
                break
        
        # Fetch thread replies for messages that have threads
        thread_messages = self._fetch_thread_replies(channel_id, messages, start_date, end_date)
        messages.extend(thread_messages)
        
        return messages
    
    def _fetch_thread_replies(
        self,
        channel_id: str,
        messages: List[Dict[str, Any]],
        start_date: datetime,
        end_date: datetime,
    ) -> List[Dict[str, Any]]:
        """
        Fetch thread replies for messages that have threads.
        
        Args:
            channel_id: Slack channel ID
            messages: List of parent messages
            start_date: Start date filter
            end_date: End date filter
            
        Returns:
            List of thread reply messages
        """
        thread_messages = []
        threads_to_fetch = []
        
        # Find messages with threads
        for msg in messages:
            thread_ts = msg.get("thread_ts") or msg.get("ts")
            if thread_ts:
                # Check if this message has replies (reply_count > 0)
                reply_count = msg.get("reply_count", 0)
                if reply_count > 0:
                    threads_to_fetch.append(thread_ts)
        
        logger.info(f"Found {len(threads_to_fetch)} threads to fetch replies for")
        
        # Fetch replies for each thread
        for i, thread_ts in enumerate(threads_to_fetch, 1):
            try:
                self._rate_limit()
                response = self.web_client.conversations_replies(
                    channel=channel_id,
                    ts=thread_ts,
                    limit=1000,  # Max replies per thread
                )
                
                if response["ok"]:
                    replies = response.get("messages", [])
                    # Skip the first message (it's the parent, already in messages)
                    if len(replies) > 1:
                        # Filter replies by date range
                        filtered_replies = []
                        for reply in replies[1:]:  # Skip parent message
                            reply_ts = float(reply.get("ts", 0))
                            reply_dt = datetime.fromtimestamp(reply_ts)
                            if start_date <= reply_dt <= end_date:
                                filtered_replies.append(reply)
                        
                        if filtered_replies:
                            logger.debug(f"Fetched {len(filtered_replies)} replies for thread {i}/{len(threads_to_fetch)}")
                            thread_messages.extend(filtered_replies)
                
            except SlackApiError as e:
                logger.warning(f"Error fetching thread replies for {thread_ts}: {e}")
            except Exception as e:
                logger.warning(f"Unexpected error fetching thread replies: {e}")
        
        logger.info(f"Total thread replies fetched: {len(thread_messages)}")
        return thread_messages
    
    def format_message_for_factory(self, message: Dict[str, Any], channel_info: Dict[str, Any]) -> Dict[str, Any]:
        """
        Format a Slack API message for the factory.
        
        Args:
            message: Raw message from Slack API
            channel_info: Channel information dict
            
        Returns:
            Formatted message dict compatible with factory
        """
        # Get user info (we'll need to fetch this separately or cache it)
        user_id = message.get("user", "")
        
        return {
            "channel": channel_info,
            "user": {"id": user_id},  # Will be enriched by factory if needed
            "text": message.get("text", ""),
            "slack_timestamp": message.get("ts"),
            "timestamp": datetime.fromtimestamp(float(message.get("ts", 0))).isoformat(),
            "thread_ts": message.get("thread_ts"),
            "subtype": message.get("subtype"),
            "raw": message,
        }
