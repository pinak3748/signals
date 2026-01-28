"""
Reminder Service Factory

Factory for creating Reminder Service instances.
"""

import os
import sys
from pathlib import Path
from typing import List, Optional, Any

# Ensure backend is in path
backend_dir = Path(__file__).parent.parent
if str(backend_dir) not in sys.path:
    sys.path.insert(0, str(backend_dir))

from factories.base_service_factory import BaseServiceFactory
from services.reminder_service import ReminderService
from models.signal import SignalStore
from services.pm_config_service import PMConfigService
from utils.logger import get_logger

logger = get_logger("factory.reminder_service")


class ReminderServiceFactory(BaseServiceFactory):
    """
    Factory for creating ReminderService instances.
    
    Dependencies:
    - signal_store: SignalStore for managing signals
    - pm_config: PMConfigService for PM identification
    
    Optional:
    - reminder_window_minutes: Minutes to wait before firing reminder
    """
    
    def __init__(
        self,
        signal_store: SignalStore = None,
        pm_config: PMConfigService = None,
        reminder_window_minutes: Optional[int] = None,
        ai_service: Optional[Any] = None
    ):
        """
        Initialize the reminder service factory.
        
        Args:
            signal_store: Signal store instance
            pm_config: PM config service instance
            reminder_window_minutes: Optional reminder window in minutes
            ai_service: Optional AI service for generating follow-up messages
        """
        super().__init__(
            signal_store=signal_store,
            pm_config=pm_config,
            reminder_window_minutes=reminder_window_minutes,
            ai_service=ai_service
        )
    
    def validate_dependencies(self) -> bool:
        """
        Validate that required dependencies are present.
        
        Returns:
            True if dependencies are valid
            
        Raises:
            ValueError: If dependencies are missing or invalid
        """
        self._check_dependencies()
        
        signal_store = self.get_dependency("signal_store")
        pm_config = self.get_dependency("pm_config")
        
        if not isinstance(signal_store, SignalStore):
            raise ValueError("signal_store must be a SignalStore instance")
        
        if not isinstance(pm_config, PMConfigService):
            raise ValueError("pm_config must be a PMConfigService instance")
        
        return True
    
    def get_required_dependencies(self) -> List[str]:
        """
        Get required dependencies.
        
        Returns:
            List of required dependency names
        """
        return ["signal_store", "pm_config"]
    
    def get_optional_dependencies(self) -> List[str]:
        """
        Get optional dependencies.
        
        Returns:
            List of optional dependency names
        """
        return ["reminder_window_minutes", "ai_service"]
    
    def create(self) -> ReminderService:
        """
        Create a new reminder service instance.
        
        Returns:
            Initialized ReminderService
            
        Raises:
            ValueError: If dependencies are invalid
        """
        logger.info("Creating reminder service...")
        
        # Validate dependencies
        self.validate_dependencies()
        
        # Get dependencies
        signal_store = self.get_dependency("signal_store")
        pm_config = self.get_dependency("pm_config")
        reminder_window_minutes = self.get_dependency("reminder_window_minutes")
        ai_service = self.get_dependency("ai_service")
        
        # Get reminder window from env if not provided
        if reminder_window_minutes is None:
            reminder_window_minutes = int(os.getenv("REMINDER_WINDOW_MINUTES", "15"))
        
        # Create service
        service = ReminderService(
            signal_store=signal_store,
            pm_config_service=pm_config,
            reminder_window_minutes=reminder_window_minutes,
            ai_service=ai_service
        )
        
        logger.info(f"✅ Reminder service created (window: {reminder_window_minutes} minutes)")
        return service
