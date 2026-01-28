"""
Celery Factory

Factory for creating and configuring Celery app instances.
"""

import os
from typing import List, Optional
from celery import Celery
from .base_service_factory import BaseServiceFactory
from utils.logger import get_logger

logger = get_logger("factory.celery")


class CeleryFactory(BaseServiceFactory):
    """
    Factory for creating Celery application instances.
    
    Optional dependencies:
    - broker_url: Redis broker URL
    - result_backend: Redis result backend URL
    - beat_schedule: Dictionary of periodic tasks
    """
    
    def __init__(
        self,
        broker_url: Optional[str] = None,
        result_backend: Optional[str] = None,
        beat_schedule: Optional[dict] = None
    ):
        """
        Initialize the Celery factory.
        
        Args:
            broker_url: Optional Redis broker URL
            result_backend: Optional Redis result backend URL
            beat_schedule: Optional beat schedule configuration
        """
        super().__init__(
            broker_url=broker_url,
            result_backend=result_backend,
            beat_schedule=beat_schedule
        )
    
    def validate_dependencies(self) -> bool:
        """
        Validate dependencies (Celery has no strict dependencies).
        
        Returns:
            Always True
        """
        return True
    
    def get_required_dependencies(self) -> List[str]:
        """
        Get required dependencies.
        
        Returns:
            Empty list (no required dependencies)
        """
        return []
    
    def get_optional_dependencies(self) -> List[str]:
        """
        Get optional dependencies.
        
        Returns:
            List of optional dependency names
        """
        return ["broker_url", "result_backend", "beat_schedule"]
    
    def create(self) -> Celery:
        """
        Create a new Celery application instance.
        
        Returns:
            Configured Celery app
        """
        logger.info("Creating Celery application...")
        
        # Get configuration from dependencies or environment
        broker_url = self.get_dependency("broker_url")
        if broker_url is None:
            broker_url = os.getenv("CELERY_BROKER_URL", "redis://localhost:6379/0")
        
        result_backend = self.get_dependency("result_backend")
        if result_backend is None:
            result_backend = os.getenv("CELERY_RESULT_BACKEND", "redis://localhost:6379/0")
        
        beat_schedule = self.get_dependency("beat_schedule")
        
        logger.info(f"Broker URL: {broker_url}")
        logger.info(f"Result backend: {result_backend}")
        
        # Create Celery app
        app = Celery(
            "signals",
            broker=broker_url,
            backend=result_backend,
            include=["tasks.reminder_tasks"]
        )
        
        # Configure Celery
        app.conf.update(
            task_serializer="json",
            accept_content=["json"],
            result_serializer="json",
            timezone="UTC",
            enable_utc=True,
            task_track_started=True,
            task_time_limit=300,  # 5 minutes
            worker_prefetch_multiplier=1,
            worker_max_tasks_per_child=1000,
        )
        
        # Set beat schedule if provided
        if beat_schedule:
            app.conf.beat_schedule = beat_schedule
            logger.info(f"Configured {len(beat_schedule)} periodic tasks")
        
        logger.info("✅ Celery app created successfully")
        return app
