"""
Reply Detection Factory

Factory for creating Reply Detection Service instances.
"""

import sys
from pathlib import Path
from typing import List

# Ensure backend is in path
backend_dir = Path(__file__).parent.parent
if str(backend_dir) not in sys.path:
    sys.path.insert(0, str(backend_dir))

from factories.base_service_factory import BaseServiceFactory
from services.reply_detection_service import ReplyDetectionService
from services.ai_service import AIService
from models.signal import SignalStore
from utils.logger import get_logger

logger = get_logger("factory.reply_detection")


class ReplyDetectionFactory(BaseServiceFactory):
    """
    Factory for creating ReplyDetectionService instances.
    
    Dependencies:
    - ai_service: AIService for analyzing replies
    - signal_store: SignalStore for managing signals
    """
    
    def __init__(
        self,
        ai_service: AIService = None,
        signal_store: SignalStore = None
    ):
        """
        Initialize the reply detection factory.
        
        Args:
            ai_service: AI service instance
            signal_store: Signal store instance
        """
        super().__init__(
            ai_service=ai_service,
            signal_store=signal_store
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
        signal_store = self.get_dependency("signal_store")
        
        if not isinstance(ai_service, AIService):
            raise ValueError("ai_service must be an AIService instance")
        
        if not isinstance(signal_store, SignalStore):
            raise ValueError("signal_store must be a SignalStore instance")
        
        return True
    
    def get_required_dependencies(self) -> List[str]:
        """
        Get required dependencies.
        
        Returns:
            List of required dependency names
        """
        return ["ai_service", "signal_store"]
    
    def create(self) -> ReplyDetectionService:
        """
        Create a new reply detection service instance.
        
        Returns:
            Initialized ReplyDetectionService
            
        Raises:
            ValueError: If dependencies are invalid
        """
        logger.info("Creating reply detection service...")
        
        # Validate dependencies
        self.validate_dependencies()
        
        # Get dependencies
        ai_service = self.get_dependency("ai_service")
        signal_store = self.get_dependency("signal_store")
        
        # Create service
        service = ReplyDetectionService(
            ai_service=ai_service,
            signal_store=signal_store
        )
        
        logger.info("✅ Reply detection service created successfully")
        return service
