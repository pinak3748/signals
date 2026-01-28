"""
Service Registry

Central registry for managing service factories and instances.
Enables dependency injection and proper service lifecycle management.
"""

from typing import Any, Dict, Optional, Type
from .base_service_factory import BaseServiceFactory
from utils.logger import get_logger

logger = get_logger("factory.registry")


class ServiceRegistry:
    """
    Central registry for service factories and instances.
    
    Features:
    - Register service factories
    - Create services with automatic dependency resolution
    - Manage singleton service instances
    - Track service creation for debugging
    """
    
    def __init__(self):
        """Initialize the service registry."""
        self._factories: Dict[str, BaseServiceFactory] = {}
        self._singletons: Dict[str, Any] = {}
        self._creation_log: list = []
    
    def register_factory(self, name: str, factory: BaseServiceFactory) -> None:
        """
        Register a service factory.
        
        Args:
            name: Service name (e.g., "pm_config", "reminder_service")
            factory: Factory instance
        """
        if name in self._factories:
            logger.warning(f"Overwriting existing factory for service '{name}'")
        
        self._factories[name] = factory
        logger.debug(f"Registered factory for service '{name}'")
    
    def get_factory(self, name: str) -> Optional[BaseServiceFactory]:
        """
        Get a registered factory by name.
        
        Args:
            name: Service name
            
        Returns:
            Factory instance or None if not found
        """
        return self._factories.get(name)
    
    def create_service(self, name: str, singleton: bool = False) -> Any:
        """
        Create a service instance using its registered factory.
        
        Args:
            name: Service name
            singleton: If True, return existing instance or create new singleton
            
        Returns:
            Service instance
            
        Raises:
            ValueError: If factory not found or dependencies invalid
        """
        if singleton and name in self._singletons:
            logger.debug(f"Returning existing singleton for service '{name}'")
            return self._singletons[name]
        
        factory = self._factories.get(name)
        if not factory:
            raise ValueError(f"No factory registered for service '{name}'")
        
        logger.info(f"Creating service '{name}'...")
        
        try:
            if singleton:
                service = factory.create_singleton()
                self._singletons[name] = service
            else:
                service = factory.create()
            
            self._creation_log.append({
                "service": name,
                "singleton": singleton,
                "factory": factory.__class__.__name__,
            })
            
            logger.info(f"✅ Service '{name}' created successfully")
            return service
            
        except Exception as e:
            logger.error(f"❌ Failed to create service '{name}': {e}")
            raise
    
    def get_singleton(self, name: str) -> Optional[Any]:
        """
        Get an existing singleton service instance.
        
        Args:
            name: Service name
            
        Returns:
            Service instance or None if not found
        """
        return self._singletons.get(name)
    
    def reset_singleton(self, name: str) -> None:
        """
        Reset a singleton service instance.
        
        Args:
            name: Service name
        """
        if name in self._singletons:
            del self._singletons[name]
            logger.debug(f"Reset singleton for service '{name}'")
        
        factory = self._factories.get(name)
        if factory:
            factory.reset_singleton()
    
    def reset_all_singletons(self) -> None:
        """Reset all singleton service instances."""
        for name in list(self._singletons.keys()):
            self.reset_singleton(name)
        logger.info("Reset all singleton services")
    
    def list_registered_services(self) -> list:
        """
        Get list of all registered service names.
        
        Returns:
            List of service names
        """
        return list(self._factories.keys())
    
    def get_creation_log(self) -> list:
        """
        Get log of all service creations.
        
        Returns:
            List of creation log entries
        """
        return self._creation_log.copy()
    
    def get_stats(self) -> Dict[str, Any]:
        """
        Get registry statistics.
        
        Returns:
            Dictionary with registry stats
        """
        return {
            "registered_factories": len(self._factories),
            "active_singletons": len(self._singletons),
            "total_creations": len(self._creation_log),
            "registered_services": self.list_registered_services(),
        }


# Global service registry instance
_global_registry: Optional[ServiceRegistry] = None


def get_service_registry() -> ServiceRegistry:
    """
    Get the global service registry instance.
    
    Returns:
        Global ServiceRegistry instance
    """
    global _global_registry
    if _global_registry is None:
        _global_registry = ServiceRegistry()
    return _global_registry


def reset_service_registry() -> None:
    """Reset the global service registry (useful for testing)."""
    global _global_registry
    _global_registry = None
