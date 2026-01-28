"""
Database Configuration

Configuration settings for PostgreSQL database connection.
"""

import os
from dataclasses import dataclass
from typing import Optional


@dataclass
class DatabaseConfig:
    """Database connection configuration."""
    
    host: str = "localhost"
    port: int = 5432
    database: str = "signals"
    user: str = "postgres"
    password: str = "postgres"
    min_connections: int = 1
    max_connections: int = 10
    connection_timeout: int = 30  # seconds
    
    @classmethod
    def from_env(cls) -> "DatabaseConfig":
        """
        Load database configuration from environment variables.
        
        Environment variables:
            DB_HOST: Database host (default: localhost)
            DB_PORT: Database port (default: 5432)
            DB_NAME: Database name (default: signals)
            DB_USER: Database user (default: postgres)
            DB_PASSWORD: Database password (default: postgres)
            DB_MIN_CONNECTIONS: Minimum pool connections (default: 1)
            DB_MAX_CONNECTIONS: Maximum pool connections (default: 10)
            DB_CONNECTION_TIMEOUT: Connection timeout in seconds (default: 30)
        
        Returns:
            DatabaseConfig instance
        """
        return cls(
            host=os.getenv("DB_HOST", "localhost"),
            port=int(os.getenv("DB_PORT", "5432")),
            database=os.getenv("DB_NAME", "signals"),
            user=os.getenv("DB_USER", "postgres"),
            password=os.getenv("DB_PASSWORD", "postgres"),
            min_connections=int(os.getenv("DB_MIN_CONNECTIONS", "1")),
            max_connections=int(os.getenv("DB_MAX_CONNECTIONS", "10")),
            connection_timeout=int(os.getenv("DB_CONNECTION_TIMEOUT", "30")),
        )
    
    @property
    def connection_string(self) -> str:
        """
        Get PostgreSQL connection string.
        
        Returns:
            Connection string in format: postgresql://user:password@host:port/database
        """
        return f"postgresql://{self.user}:{self.password}@{self.host}:{self.port}/{self.database}"
    
    @property
    def connection_params(self) -> dict:
        """
        Get connection parameters as dictionary.
        
        Returns:
            Dictionary with connection parameters for psycopg
        """
        return {
            "host": self.host,
            "port": self.port,
            "dbname": self.database,
            "user": self.user,
            "password": self.password,
        }


# Global config instance (lazy loaded)
_config: Optional[DatabaseConfig] = None


def get_database_config() -> DatabaseConfig:
    """
    Get database configuration singleton.
    
    Returns:
        DatabaseConfig instance
    """
    global _config
    if _config is None:
        _config = DatabaseConfig.from_env()
    return _config
