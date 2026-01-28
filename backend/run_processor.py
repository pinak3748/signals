#!/usr/bin/env python3
"""
Standalone Message Processor Runner

Run this script to start the message processing pipeline independently
of the FastAPI server. This is useful for:
- Development and testing
- Running the processor as a separate service
- Debugging the pipeline

Usage:
    python run_processor.py
    
    # With specific channels
    python run_processor.py --channels C123456,C789012
    
    # Without JSONL storage
    python run_processor.py --no-jsonl

The processor will:
1. Connect to Slack via Socket Mode
2. Listen for real-time messages
3. Process them through the factory
4. Generate signals
5. Store signals in memory and signals.jsonl
"""

import sys
import argparse
from pathlib import Path

# Add parent directory to path
sys.path.insert(0, str(Path(__file__).parent))

from services import MessageProcessorService
from utils.logger import get_logger

logger = get_logger("run_processor")


def main():
    """Main entry point."""
    parser = argparse.ArgumentParser(
        description="Run the message processor service"
    )
    parser.add_argument(
        "--app-token",
        help="Slack App-Level Token (xapp-...). Falls back to SLACK_APP_TOKEN env var.",
        default=None,
    )
    parser.add_argument(
        "--bot-token",
        help="Slack Bot Token (xoxb-...). Falls back to SLACK_BOT_TOKEN env var.",
        default=None,
    )
    parser.add_argument(
        "--channels",
        "-c",
        help="Comma-separated list of channel IDs to monitor (optional)",
        default=None,
    )
    parser.add_argument(
        "--no-jsonl",
        action="store_true",
        help="Disable storing raw messages in JSONL file",
    )
    
    args = parser.parse_args()
    
    # Parse channel filter
    filter_channels = None
    if args.channels:
        filter_channels = [c.strip() for c in args.channels.split(",")]
    
    try:
        # Create service
        service = MessageProcessorService(
            app_token=args.app_token,
            bot_token=args.bot_token,
            filter_channels=filter_channels,
            store_jsonl=not args.no_jsonl,
        )
        
        # Start service (this blocks until interrupted)
        service.start()
    
    except KeyboardInterrupt:
        logger.info("🛑 Interrupted by user")
        if service:
            service.stop()
        sys.exit(0)
    
    except ValueError as e:
        logger.error(f"❌ Configuration error: {e}")
        logger.error("\nMake sure you have set the following environment variables:")
        logger.error("  - SLACK_APP_TOKEN")
        logger.error("  - SLACK_BOT_TOKEN")
        logger.error("\nOr provide them via command line arguments.")
        sys.exit(1)
    
    except Exception as e:
        logger.error(f"❌ Unexpected error: {e}", exc_info=True)
        sys.exit(1)


if __name__ == "__main__":
    main()
