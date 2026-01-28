"""
Reminder Detection Factory

Factory for creating Reminder Detection Service instances.
"""

import sys
from pathlib import Path
from typing import List

# Ensure backend is in path
backend_dir = Path(__file__).parent.parent
if str(backend_dir) not in sys.path:
    sys.path.insert(0, str(backend_dir))

from factories.base_service_factory import BaseServiceFactory
from services.reminder_detection_service import ReminderDetectionService
from services.ai_service import AIService
from services.pm_config_service import PMConfigService
from utils.logger import get_logger

logger = get_logger("factory.reminder_detection")


class ReminderDetectionFactory(BaseServiceFactory):
    """
    Factory for creating ReminderDetectionService instances.
    
    Dependencies:
    - ai_service: AIService for message analysis
    - pm_config: PMConfigService for PM identification
    """
    
    def __init__(self, ai_service: AIService = None, pm_config: PMConfigService = None):
        """
        Initialize the reminder detection factory.
        
        Args:
            ai_service: AI service instance
            pm_config: PM config service instance
        """
        super().__init__(
            ai_service=ai_service,
            pm_config=pm_config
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
        
        ai_service = self.get_dependency("ai_service")
        pm_config = self.get_dependency("pm_config")
        
        if not isinstance(ai_service, AIService):
            raise ValueError("ai_service must be an AIService instance")
        
        if not isinstance(pm_config, PMConfigService):
            raise ValueError("pm_config must be a PMConfigService instance")
        
        return True
    
    def get_required_dependencies(self) -> List[str]:
        """
        Get required dependencies.
        
        Returns:
            List of required dependency names
        """
        return ["ai_service", "pm_config"]
    
    def create(self) -> ReminderDetectionService:
        """
        Create a new reminder detection service instance.
        
        Returns:
            Initialized ReminderDetectionService
            
        Raises:
            ValueError: If dependencies are invalid
        """
        logger.info("Creating reminder detection service...")
        
        # Validate dependencies
        self.validate_dependencies()
        
        # Get dependencies
        ai_service = self.get_dependency("ai_service")
        pm_config = self.get_dependency("pm_config")
        
        # Create service
        service = ReminderDetectionService(
            ai_service=ai_service,
            pm_config_service=pm_config
        )
        
        logger.info("✅ Reminder detection service created successfully")
        return service
