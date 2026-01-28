"""
Reminder Tasks

Celery tasks for checking and firing PM reminders.
"""

import os
import sys
from pathlib import Path
from datetime import datetime
from typing import List, Optional, Any

# Add backend directory to Python path FIRST
backend_dir = Path(__file__).parent.parent
if str(backend_dir) not in sys.path:
    sys.path.insert(0, str(backend_dir))

# NOW import local modules
from celery import shared_task
from utils.logger import get_logger
from factories.pm_config_factory import PMConfigFactory
from factories.reminder_service_factory import ReminderServiceFactory
from services.ai_service import AIService
from models.signal import SignalStore
from slack_sdk import WebClient

logger = get_logger("tasks.reminders")

# Cache for service instances to reduce overhead
_service_cache = {
    "pm_config": None,
    "signal_store": None,
    "ai_service": None,
    "web_client": None,
}
_cache_initialized = False


def _initialize_services():
    """
    Initialize core services for reminder tasks.
    Services are cached to reduce instantiation overhead on repeated Celery task executions.
    
    Returns:
        Tuple of (pm_config, signal_store, ai_service, web_client)
    """
    global _service_cache, _cache_initialized
    
    # Check if services are already initialized
    if _cache_initialized and all(_service_cache.values()):
        logger.debug("Using cached service instances")
        return (
            _service_cache["pm_config"],
            _service_cache["signal_store"],
            _service_cache["ai_service"],
            _service_cache["web_client"]
        )
    
    logger.info("Initializing services for reminder tasks...")
    
    try:
        # Ensure backend directory is in Python path for database imports
        backend_dir = Path(__file__).parent.parent
        if str(backend_dir) not in sys.path:
            sys.path.insert(0, str(backend_dir))
            logger.debug(f"Added {backend_dir} to Python path for database imports")
        
        # Pre-initialize database connection to ensure it's available
        # This helps ensure the db module can be imported correctly
        try:
            from db import get_db_connection, initialize_database
            logger.info("Pre-initializing database connection for Celery worker...")
            db = get_db_connection()
            if db.connect():
                logger.info("✅ Database connection established in Celery worker")
                initialize_database(db)
            else:
                logger.warning("⚠️  Database connection failed in Celery worker - will use fallback")
        except ImportError as e:
            logger.warning(f"⚠️  Could not import db module: {e}")
            logger.warning("SignalStore will attempt to initialize database itself")
        except Exception as e:
            logger.warning(f"⚠️  Database pre-initialization failed: {e}")
            logger.warning("SignalStore will attempt to initialize database itself")
        
        # Initialize PM config
        pm_config_factory = PMConfigFactory()
        pm_config = pm_config_factory.create()
        _service_cache["pm_config"] = pm_config
        
        # Initialize signal store (will use pre-initialized DB connection if available)
        signal_store = SignalStore()
        _service_cache["signal_store"] = signal_store
        
        # Initialize AI service
        ai_service = AIService()
        _service_cache["ai_service"] = ai_service
        
        # Initialize Slack web client (lightweight, no socket mode overhead)
        bot_token = os.getenv("SLACK_BOT_TOKEN")
        if bot_token:
            web_client = WebClient(token=bot_token)
            _service_cache["web_client"] = web_client
        else:
            logger.warning("SLACK_BOT_TOKEN not configured - Slack posting will fail")
            _service_cache["web_client"] = None
        
        _cache_initialized = True
        logger.info("✅ Services initialized and cached")
        
        return (pm_config, signal_store, ai_service, _service_cache["web_client"])
        
    except Exception as e:
        logger.error(f"Failed to initialize services: {e}", exc_info=True)
        raise


@shared_task(name="tasks.reminder_tasks.check_and_fire_reminders")
def check_and_fire_reminders():
    """
    Periodic task that checks for reminders due to fire and fires them.
    
    Runs every minute to check if any reminders are due.
    Uses cached service instances for improved performance.
    """
    logger.info("🔔 Checking for reminders due to fire...")
    
    try:
        # Initialize/retrieve cached services
        pm_config, signal_store, ai_service, web_client = _initialize_services()
        
        if not pm_config.has_pms_configured():
            logger.info("No PMs configured - skipping reminder check")
            return {"status": "skipped", "reason": "No PMs configured"}
        
        if not web_client:
            logger.error("SLACK_BOT_TOKEN not configured - cannot fire reminders")
            return {"status": "error", "reason": "SLACK_BOT_TOKEN not configured"}
        
        # Create reminder service factory
        reminder_service_factory = ReminderServiceFactory(
            signal_store=signal_store,
            pm_config=pm_config
        )
        reminder_service = reminder_service_factory.create()
        
        # Get reminders due to fire
        due_reminders = reminder_service.get_reminders_due_to_fire()
        
        if not due_reminders:
            logger.info("No reminders due to fire")
            return {"status": "success", "reminders_fired": 0}
        
        logger.info(f"Found {len(due_reminders)} reminder(s) due to fire")
        
        fired_count = 0
        failed_count = 0
        
        for reminder in due_reminders:
            try:
                result = process_reminder_fire_sync(
                    reminder_signal_id=reminder.signal_id,
                    reminder_service=reminder_service,
                    ai_service=ai_service,
                    web_client=web_client,
                    signal_store=signal_store
                )
                
                if result.get("success"):
                    fired_count += 1
                else:
                    failed_count += 1
                    
            except Exception as e:
                logger.error(f"Error firing reminder {reminder.signal_id}: {e}", exc_info=True)
                failed_count += 1
        
        logger.info(f"✅ Reminder check complete: {fired_count} fired, {failed_count} failed")
        
        return {
            "status": "success",
            "reminders_fired": fired_count,
            "reminders_failed": failed_count,
            "total_checked": len(due_reminders)
        }
        
    except Exception as e:
        logger.error(f"Error in check_and_fire_reminders: {e}", exc_info=True)
        return {
            "status": "error",
            "error": str(e)
        }


@shared_task(name="tasks.reminder_tasks.process_reminder_fire")
def process_reminder_fire(reminder_signal_id: str):
    """
    Fire a specific reminder.
    
    Args:
        reminder_signal_id: Signal ID of the reminder to fire
        
    Returns:
        Dictionary with result
    """
    logger.info(f"🔔 Firing reminder: {reminder_signal_id}")
    
    try:    
        # Initialize/retrieve cached services
        pm_config, signal_store, ai_service, web_client = _initialize_services()
        
        if not web_client:
            logger.error("SLACK_BOT_TOKEN not configured")
            return {"success": False, "error": "SLACK_BOT_TOKEN not configured"}
        
        # Get the reminder signal
        reminder_signal = signal_store.get_signal_by_id(reminder_signal_id)
        if not reminder_signal:
            logger.error(f"Reminder signal {reminder_signal_id} not found")
            return {"success": False, "error": "Signal not found"}
        
        # Create reminder service factory
        reminder_service_factory = ReminderServiceFactory(
            signal_store=signal_store,
            pm_config=pm_config
        )
        reminder_service = reminder_service_factory.create()
        
        # Fire the reminder
        result = process_reminder_fire_sync(
            reminder_signal_id=reminder_signal_id,
            reminder_service=reminder_service,
            ai_service=ai_service,
            web_client=web_client,
            signal_store=signal_store
        )
        
        return result
        
    except Exception as e:
        logger.error(f"Error firing reminder {reminder_signal_id}: {e}", exc_info=True)
        return {
            "success": False,
            "error": str(e)
        }


def process_reminder_fire_sync(
    reminder_signal_id: str,
    reminder_service,
    ai_service,
    web_client,
    signal_store: Optional[Any] = None
) -> dict:
    """
    Synchronous helper to fire a reminder.
    
    Args:
        reminder_signal_id: Signal ID
        reminder_service: ReminderService instance
        ai_service: AIService instance
        web_client: Slack WebClient instance
        signal_store: Optional SignalStore instance (creates new if not provided)
        
    Returns:
        Dictionary with result
    """
    # Reuse signal_store if provided to avoid multiple DB connections
    if signal_store is None:
        from models.signal import SignalStore
        signal_store = SignalStore()
    
    # Get the reminder signal
    reminder_signal = signal_store.get_signal_by_id(reminder_signal_id)
    if not reminder_signal:
        return {"success": False, "error": "Signal not found"}
    
    # Check if already fired or cancelled
    metadata = reminder_signal.extra_metadata or {}
    status = metadata.get("status", "pending")
    
    if status in ["fired", "cancelled", "completed"]:
        logger.info(f"Reminder {reminder_signal_id} already {status}")
        return {"success": True, "skipped": True, "reason": f"Already {status}"}
    
    # Check if reply was received (double-check)
    # This is redundant with reply detection in message processor, but good to have
    has_reply = reminder_service.check_for_reply(reminder_signal)
    if has_reply:
        logger.info(f"Reminder {reminder_signal_id} has reply - cancelling")
        reminder_service.cancel_reminder(reminder_signal_id, reason="reply_detected")
        return {"success": True, "cancelled": True, "reason": "Reply detected"}
    
    # Get follow-up message from metadata if available, otherwise generate one
    reminder_message = None
    metadata = reminder_signal.extra_metadata or {}
    
    if metadata.get("follow_up_message"):
        # Use the pre-generated follow-up message
        reminder_message = metadata.get("follow_up_message")
        logger.info(f"Using pre-generated follow-up message: {reminder_message[:100]}...")
    else:
        # Fallback: Generate reminder message on the fly
        original_message = reminder_signal.aggregated_text
        
        # Calculate time elapsed
        from datetime import datetime
        created_at = datetime.fromisoformat(reminder_signal.created_at.replace('Z', '+00:00'))
        now = datetime.utcnow()
        time_diff = now - created_at
        minutes_elapsed = int(time_diff.total_seconds() / 60)
        
        context = {
            "channel_name": reminder_signal.channel_name,
            "time_elapsed": f"{minutes_elapsed} minutes",
            "project_name": reminder_signal.project_name
        }
        
        reminder_message = ai_service.generate_reminder_message(
            original_message=original_message,
            context=context
        )
        
        logger.info(f"Generated reminder message on the fly: {reminder_message[:100]}...")
    
    # Post to Slack
    try:
        message_params = {
            "channel": reminder_signal.channel_id,
            "text": reminder_message,
        }
        
        # Post in thread if original was in thread
        if reminder_signal.thread_id:
            message_params["thread_ts"] = reminder_signal.thread_id
        
        response = web_client.chat_postMessage(**message_params)
        
        if response["ok"]:
            ts = response["message"]["ts"]
            logger.info(f"✅ Reminder posted to Slack: {ts}")
            
            # Mark reminder as fired
            reminder_service.mark_reminder_fired(reminder_signal_id)
            
            return {
                "success": True,
                "reminder_signal_id": reminder_signal_id,
                "slack_message_ts": ts,
                "reminder_message": reminder_message
            }
        else:
            error = response.get("error", "Unknown error")
            logger.error(f"Failed to post reminder to Slack: {error}")
            return {"success": False, "error": f"Slack API error: {error}"}
            
    except Exception as e:
        logger.error(f"Error posting reminder to Slack: {e}", exc_info=True)
        return {"success": False, "error": str(e)}
