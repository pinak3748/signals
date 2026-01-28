"""
PM Configuration Service

Manages configuration for Project Manager user identification.
Determines which users are PMs to enable special handling of their messages.
"""

import os
from typing import List, Set
from utils.logger import get_logger

logger = get_logger("pm_config")


class PMConfigService:
    """
    Service for managing PM (Project Manager) configuration.
    
    Features:
    - Load PM user IDs from environment configuration
    - Check if a user is a PM
    - Reload configuration dynamically
    - Support multiple PMs across all projects
    """
    
    def __init__(self, pm_user_ids: List[str]):
        """
        Initialize the PM configuration service.
        
        Args:
            pm_user_ids: List of Slack user IDs that are PMs
        """
        self._pm_user_ids: Set[str] = set(pm_user_ids)
        logger.info(f"PM Config initialized with {len(self._pm_user_ids)} PM user(s)")
        
        if self._pm_user_ids:
            logger.info(f"PM Users: {', '.join(self._pm_user_ids)}")
        else:
            logger.warning("No PM users configured - PM reminder system will be inactive")
    
    def is_pm_user(self, user_id: str) -> bool:
        """
        Check if a user ID belongs to a PM.
        
        Args:
            user_id: Slack user ID to check
            
        Returns:
            True if user is a PM, False otherwise
        """
        if not user_id:
            return False
        
        is_pm = user_id in self._pm_user_ids
        
        if is_pm:
            logger.debug(f"User {user_id} is a PM")
        
        return is_pm
    
    def get_pm_user_ids(self) -> List[str]:
        """
        Get all configured PM user IDs.
        
        Returns:
            List of PM user IDs
        """
        return list(self._pm_user_ids)
    
    def has_pms_configured(self) -> bool:
        """
        Check if any PMs are configured.
        
        Returns:
            True if at least one PM is configured, False otherwise
        """
        return len(self._pm_user_ids) > 0
    
    def add_pm_user(self, user_id: str) -> None:
        """
        Add a PM user ID to the configuration.
        
        Args:
            user_id: Slack user ID to add
        """
        if user_id and user_id not in self._pm_user_ids:
            self._pm_user_ids.add(user_id)
            logger.info(f"Added PM user: {user_id}")
    
    def remove_pm_user(self, user_id: str) -> None:
        """
        Remove a PM user ID from the configuration.
        
        Args:
            user_id: Slack user ID to remove
        """
        if user_id in self._pm_user_ids:
            self._pm_user_ids.remove(user_id)
            logger.info(f"Removed PM user: {user_id}")
    
    def reload_config(self, pm_user_ids: List[str]) -> None:
        """
        Reload PM configuration with new user IDs.
        
        Args:
            pm_user_ids: New list of PM user IDs
        """
        old_count = len(self._pm_user_ids)
        self._pm_user_ids = set(pm_user_ids)
        new_count = len(self._pm_user_ids)
        
        logger.info(f"PM config reloaded: {old_count} -> {new_count} PM users")
    
    @staticmethod
    def load_from_env() -> List[str]:
        """
        Load PM user IDs from environment variable.
        
        Returns:
            List of PM user IDs from PM_USER_IDS env var
        """
        pm_user_ids_str = os.getenv("PM_USER_IDS", "")
        
        if not pm_user_ids_str:
            logger.warning("PM_USER_IDS environment variable not set")
            return []
        
        # Parse comma-separated user IDs
        pm_user_ids = [uid.strip() for uid in pm_user_ids_str.split(",") if uid.strip()]
        
        logger.info(f"Loaded {len(pm_user_ids)} PM user ID(s) from environment")
        return pm_user_ids
    
    def get_stats(self) -> dict:
        """
        Get service statistics.
        
        Returns:
            Dictionary with service stats
        """
        return {
            "pm_count": len(self._pm_user_ids),
            "pm_user_ids": list(self._pm_user_ids),
            "has_pms": self.has_pms_configured(),
        }
