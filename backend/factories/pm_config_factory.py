"""
PM Config Factory

Factory for creating PM Configuration Service instances.
"""

from typing import List

# Direct imports - these are safe because:
# - base_service_factory doesn't import from services
# - pm_config_service only imports utils
import sys
from pathlib import Path

# Ensure backend is in path
backend_dir = Path(__file__).parent.parent
if str(backend_dir) not in sys.path:
    sys.path.insert(0, str(backend_dir))

from factories.base_service_factory import BaseServiceFactory
from services.pm_config_service import PMConfigService
from utils.logger import get_logger

logger = get_logger("factory.pm_config")


class PMConfigFactory(BaseServiceFactory):
    """
    Factory for creating PMConfigService instances.
    
    Creates PM configuration service with user IDs loaded from environment
    or provided explicitly.
    """
    
    def __init__(self, pm_user_ids: List[str] = None):
        """
        Initialize the PM config factory.
        
        Args:
            pm_user_ids: Optional list of PM user IDs (loads from env if not provided)
        """
        super().__init__(pm_user_ids=pm_user_ids)
    
    def validate_dependencies(self) -> bool:
        """
        Validate dependencies (PM config has no external dependencies).
        
        Returns:
            Always True
        """
        # PM config service has no external dependencies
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
            List containing 'pm_user_ids'
        """
        return ["pm_user_ids"]
    
    def create(self) -> PMConfigService:
        """
        Create a new PM configuration service instance.
        
        Returns:
            Initialized PMConfigService
        """
        logger.info("Creating PM configuration service...")
        
        # Get PM user IDs from dependencies or load from environment
        pm_user_ids = self.get_dependency("pm_user_ids")
        
        if pm_user_ids is None:
            logger.debug("Loading PM user IDs from environment...")
            pm_user_ids = PMConfigService.load_from_env()
        
        # Validate PM user IDs
        if not isinstance(pm_user_ids, list):
            raise ValueError("pm_user_ids must be a list")
        
        # Create service
        service = PMConfigService(pm_user_ids=pm_user_ids)
        
        logger.info(f"✅ PM config service created with {len(pm_user_ids)} PM(s)")
        return service
