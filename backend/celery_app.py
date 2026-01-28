"""
Celery Application

Configures Celery for running background tasks, particularly for reminder firing.
"""

import os
import sys
from pathlib import Path
from celery import Celery
from celery.schedules import crontab

# Add backend directory to Python path for imports
backend_dir = Path(__file__).parent
if str(backend_dir) not in sys.path:
    sys.path.insert(0, str(backend_dir))

from utils.logger import get_logger

logger = get_logger("celery")


# Get configuration from environment
CELERY_BROKER_URL = os.getenv("CELERY_BROKER_URL", "redis://localhost:6379/0")
CELERY_RESULT_BACKEND = os.getenv("CELERY_RESULT_BACKEND", "redis://localhost:6379/0")

logger.info(f"Initializing Celery with broker: {CELERY_BROKER_URL}")

# Create Celery app
celery_app = Celery(
    "signals",
    broker=CELERY_BROKER_URL,
    backend=CELERY_RESULT_BACKEND,
    include=["tasks.reminder_tasks"]  # Import tasks module
)

# Configure Celery
celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    task_track_started=True,
    task_time_limit=300,  # 5 minutes max per task
    worker_prefetch_multiplier=1,  # Take one task at a time
    worker_max_tasks_per_child=1000,  # Restart worker after 1000 tasks
)

# Configure periodic tasks (Celery Beat)
celery_app.conf.beat_schedule = {
    "check-and-fire-reminders": {
        "task": "tasks.reminder_tasks.check_and_fire_reminders",
        "schedule": 60.0,  # Run every 60 seconds (1 minute)
    },
}

logger.info("✅ Celery app initialized with periodic tasks")


if __name__ == "__main__":
    # For testing: run worker directly
    celery_app.start()
