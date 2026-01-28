"""
Base Service Factory Pattern

Provides abstract base class for all service factories to ensure
consistent initialization, dependency injection, and lifecycle management.
"""

from abc import ABC, abstractmethod
from typing import Any, Dict, List, Optional
from utils.logger import get_logger

logger = get_logger("factory.service")


class BaseServiceFactory(ABC):
    """
    Abstract base class for all service factories.
    
    Each service factory is responsible for:
    1. Validating dependencies before service creation
    2. Creating and initializing service instances
    3. Managing service configuration
    4. Providing clear error messages when dependencies are missing
    
    This pattern ensures:
    - Consistent service initialization across the codebase
    - Explicit dependency declaration
    - Easier testing through dependency injection
    - Better debugging with centralized service creation
    """
    
    def __init__(self, **dependencies):
        """
        Initialize the factory with its dependencies.
        
        Args:
            **dependencies: Named dependencies required by this factory
        """
        self.dependencies = dependencies
        self._service_instance: Optional[Any] = None
    
    @abstractmethod
    def validate_dependencies(self) -> bool:
        """
        Validate that all required dependencies are present and valid.
        
        Returns:
            True if all dependencies are valid, False otherwise
            
        Raises:
            ValueError: If critical dependencies are missing or invalid
        """
        pass
    
    @abstractmethod
    def create(self) -> Any:
        """
        Create and return a new service instance.
        
        Returns:
            Initialized service instance
            
        Raises:
            ValueError: If dependencies are invalid
            RuntimeError: If service creation fails
        """
        pass
    
    @abstractmethod
    def get_required_dependencies(self) -> List[str]:
        """
        Get list of required dependency names.
        
        Returns:
            List of required dependency names
        """
        pass
    
    def get_optional_dependencies(self) -> List[str]:
        """
        Get list of optional dependency names.
        
        Returns:
            List of optional dependency names (default: empty list)
        """
        return []
    
    def create_singleton(self) -> Any:
        """
        Create or return existing singleton service instance.
        
        Returns:
            Service instance (creates new one if doesn't exist)
        """
        if self._service_instance is None:
            self._service_instance = self.create()
        return self._service_instance
    
    def reset_singleton(self) -> None:
        """Reset the singleton instance (useful for testing)."""
        self._service_instance = None
    
    def _check_dependencies(self) -> None:
        """
        Internal method to check dependencies before creation.
        
        Raises:
            ValueError: If required dependencies are missing
        """
        required = self.get_required_dependencies()
        missing = [dep for dep in required if dep not in self.dependencies or self.dependencies[dep] is None]
        
        if missing:
            raise ValueError(
                f"{self.__class__.__name__} missing required dependencies: {', '.join(missing)}"
            )
    
    def get_dependency(self, name: str, default: Any = None) -> Any:
        """
        Get a dependency by name.
        
        Args:
            name: Dependency name
            default: Default value if not found
            
        Returns:
            Dependency value or default
        """
        return self.dependencies.get(name, default)
    
    def has_dependency(self, name: str) -> bool:
        """
        Check if a dependency exists.
        
        Args:
            name: Dependency name
            
        Returns:
            True if dependency exists, False otherwise
        """
        return name in self.dependencies and self.dependencies[name] is not None
