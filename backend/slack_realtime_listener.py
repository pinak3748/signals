"""
Standalone Slack Real-time Message Listener

This script connects to Slack via Socket Mode and listens for real-time messages,
storing them in a JSON file (JSONL format - one JSON object per line).

Requirements:
    - slack-sdk>=3.27.1
    - python-dotenv>=1.0.0 (optional, for .env file support)

Setup:
    1. Install dependencies: pip install slack-sdk python-dotenv
    2. Set environment variables:
       - SLACK_APP_TOKEN (xapp-...)
       - SLACK_BOT_TOKEN (xoxb-...)
    3. Or create a .env file with these variables
    4. Run: python slack_realtime_listener.py

The script will:
    - Connect to Slack via Socket Mode
    - Listen for all messages in channels the bot is in
    - Store messages in slack_messages.jsonl (one JSON object per line)
    - Continue running until interrupted (Ctrl+C)
"""

import json
import os
import signal
import sys
from datetime import datetime
from pathlib import Path
from typing import Optional

try:
    from slack_sdk import WebClient
    from slack_sdk.socket_mode import SocketModeClient
    from slack_sdk.socket_mode.request import SocketModeRequest
    from slack_sdk.socket_mode.response import SocketModeResponse
except ImportError:
    print("Error: slack-sdk is not installed.")
    print("Install it with: pip install slack-sdk")
    sys.exit(1)

try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    # dotenv is optional
    pass

from utils.logger import get_logger

logger = get_logger("slack.listener")


class SlackRealtimeListener:
    """Listens to real-time Slack messages and stores them in JSON format."""

    def __init__(
        self,
        app_token: Optional[str] = None,
        bot_token: Optional[str] = None,
        output_file: Optional[str] = None,
        filter_channels: Optional[list] = None,
    ):
        """
        Initialize the Slack real-time listener.

        Args:
            app_token: Slack App-Level Token (xapp-...). Required for Socket Mode.
            bot_token: Slack Bot Token (xoxb-...). Required for API calls.
            output_file: Path to output JSONL file. Defaults to slack_messages.jsonl
            filter_channels: Optional list of channel IDs to filter. If None, listens to all channels.
        """
        self.app_token = app_token or os.getenv("SLACK_APP_TOKEN")
        self.bot_token = bot_token or os.getenv("SLACK_BOT_TOKEN")
        self.filter_channels = filter_channels or []

        if not self.app_token:
            raise ValueError(
                "SLACK_APP_TOKEN is required. Set it as an environment variable or pass it to __init__."
            )
        if not self.bot_token:
            raise ValueError(
                "SLACK_BOT_TOKEN is required. Set it as an environment variable or pass it to __init__."
            )

        # Setup output file
        if output_file:
            self.output_path = Path(output_file)
        else:
            self.output_path = Path("slack_messages.jsonl")
        
        self.output_path.parent.mkdir(parents=True, exist_ok=True)

        # Initialize Slack clients
        self.web_client = WebClient(token=self.bot_token)
        self.socket_client = SocketModeClient(
            app_token=self.app_token,
            web_client=self.web_client,
        )

        # Track message count
        self.message_count = 0
        self.running = True

        # Setup signal handlers for graceful shutdown
        signal.signal(signal.SIGINT, self._signal_handler)
        signal.signal(signal.SIGTERM, self._signal_handler)

    def _signal_handler(self, signum, frame):
        """Handle shutdown signals gracefully."""
        logger.info(f"Received signal {signum}. Shutting down gracefully...")
        logger.info(f"Total messages stored: {self.message_count}")
        self.running = False
        if self.socket_client:
            self.socket_client.close()
        sys.exit(0)

    def _should_process_message(self, channel_id: str) -> bool:
        """Check if message should be processed based on channel filters."""
        if not self.filter_channels:
            return True
        return channel_id in self.filter_channels

    def _get_user_info(self, user_id: str) -> dict:
        """Get user information from Slack API."""
        try:
            response = self.web_client.users_info(user=user_id)
            if response["ok"]:
                user = response["user"]
                logger.debug(f"Fetched user info for {user_id}: {user.get('name', 'unknown')}")
                return {
                    "id": user.get("id"),
                    "name": user.get("name"),
                    "real_name": user.get("real_name"),
                    "display_name": user.get("profile", {}).get("display_name"),
                    "email": user.get("profile", {}).get("email"),
                    "is_bot": user.get("is_bot", False),
                }
        except Exception as e:
            logger.warning(f"Could not fetch user info for {user_id}: {e}")
        return {"id": user_id}

    def _get_channel_info(self, channel_id: str) -> dict:
        """Get channel information from Slack API."""
        try:
            response = self.web_client.conversations_info(channel=channel_id)
            if response["ok"]:
                channel = response["channel"]
                logger.debug(f"Fetched channel info for {channel_id}: {channel.get('name', 'unknown')}")
                return {
                    "id": channel.get("id"),
                    "name": channel.get("name"),
                    "is_private": channel.get("is_private", False),
                }
        except Exception as e:
            logger.warning(f"Could not fetch channel info for {channel_id}: {e}")
        return {"id": channel_id}

    def _store_message(self, message_data: dict):
        """Store a message to the JSONL file."""
        try:
            with self.output_path.open("a", encoding="utf-8") as f:
                json_line = json.dumps(message_data, ensure_ascii=False)
                f.write(json_line + "\n")
            self.message_count += 1
            if self.message_count % 10 == 0:
                logger.debug(f"Stored {self.message_count} messages...")
        except Exception as e:
            logger.error(f"Error storing message: {e}", exc_info=True)

    def _process_message(self, event_data: dict):
        """Process a message event and store it."""
        channel_id = event_data.get("channel")
        if not channel_id:
            return

        # Check if we should process this channel
        if not self._should_process_message(channel_id):
            return

        # Skip bot messages and system messages
        subtype = event_data.get("subtype")
        if subtype in ["bot_message", "channel_join", "channel_leave", "channel_topic", "channel_purpose"]:
            return

        # Skip messages without text
        text = event_data.get("text", "").strip()
        if not text:
            return

        # Get user and channel info
        user_id = event_data.get("user", "")
        user_info = self._get_user_info(user_id) if user_id else {}
        channel_info = self._get_channel_info(channel_id)

        # Build message record
        message_record = {
            "timestamp": datetime.utcnow().isoformat(),
            "slack_timestamp": event_data.get("ts"),
            "event_type": "message",
            "channel": channel_info,
            "user": user_info,
            "text": text,
            "thread_ts": event_data.get("thread_ts"),  # If in a thread
            "subtype": subtype,
            "raw_event": event_data,  # Include full event for reference
        }

        # Store the message
        self._store_message(message_record)

        # Log message for visibility
        channel_name = channel_info.get("name", channel_id)
        user_name = user_info.get("name") or user_info.get("real_name") or user_id
        logger.info(f"[{channel_name}] {user_name}: {text[:100]}")

    def on_message(self, client: SocketModeClient, req: SocketModeRequest):
        """Handle incoming message events."""
        if req.type == "events_api":
            event = req.payload.get("event", {})
            event_type = event.get("type")

            if event_type == "message":
                self._process_message(event)

            # Acknowledge the event
            response = SocketModeResponse(envelope_id=req.envelope_id)
            client.send_socket_mode_response(response)

    def start(self):
        """Start listening for Slack messages."""
        logger.info("=" * 60)
        logger.info("Slack Real-time Message Listener")
        logger.info("=" * 60)
        logger.info(f"Output file: {self.output_path.absolute()}")
        if self.filter_channels:
            logger.info(f"Filtering channels: {self.filter_channels}")
        else:
            logger.info("Listening to all channels")
        logger.info("Press Ctrl+C to stop")
        logger.info("=" * 60)

        # Register message handler
        self.socket_client.socket_mode_request_listeners.append(self.on_message)

        # Connect and start listening
        try:
            logger.info("Connecting to Slack...")
            self.socket_client.connect()
            logger.info("✅ Connected to Slack! Listening for messages...")

            # Keep the script running
            while self.running:
                import time
                time.sleep(1)

        except KeyboardInterrupt:
            logger.info("Interrupted by user")
        except Exception as e:
            logger.error(f"Error in Slack listener: {e}", exc_info=True)
        finally:
            logger.info(f"Total messages stored: {self.message_count}")
            logger.info(f"Messages saved to: {self.output_path.absolute()}")
            if self.socket_client:
                self.socket_client.close()
                logger.info("Slack socket client closed")


def main():
    """Main entry point."""
    import argparse

    parser = argparse.ArgumentParser(
        description="Listen to real-time Slack messages and store them in JSON"
    )
    parser.add_argument(
        "--app-token",
        help="Slack App-Level Token (xapp-...)",
        default=None,
    )
    parser.add_argument(
        "--bot-token",
        help="Slack Bot Token (xoxb-...)",
        default=None,
    )
    parser.add_argument(
        "--output",
        "-o",
        help="Output JSONL file path (default: slack_messages.jsonl)",
        default=None,
    )
    parser.add_argument(
        "--channels",
        "-c",
        help="Comma-separated list of channel IDs to filter (optional)",
        default=None,
    )

    args = parser.parse_args()

    # Parse channel filter
    filter_channels = None
    if args.channels:
        filter_channels = [c.strip() for c in args.channels.split(",")]

    try:
        listener = SlackRealtimeListener(
            app_token=args.app_token,
            bot_token=args.bot_token,
            output_file=args.output,
            filter_channels=filter_channels,
        )
        listener.start()
    except ValueError as e:
        logger.error(f"Configuration error: {e}")
        sys.exit(1)
    except Exception as e:
        logger.error(f"Unexpected error: {e}", exc_info=True)
        sys.exit(1)


if __name__ == "__main__":
    main()
